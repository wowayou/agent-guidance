"""Passive socket summaries for already-attributed client PIDs. No file output."""
import collections
import datetime
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

def split_endpoint(v):
    addr,port=v.rsplit(":",1)
    return addr.strip("[]").split("%")[0], int(port) if port.isdigit() else 0

def classify(addr):
    if addr=="*":
        return "?", "any"
    ip=ipaddress.ip_address(addr.split("%")[0])
    host=getattr(ip,"ipv4_mapped",None) or ip
    return str(ip.version), "any" if host.is_unspecified else "loop" if host.is_loopback else "specific"

def linux_ids(targets):
    ids={}
    for pid in targets:
        try:
            # Field 22, after the parenthesized command.
            ids[pid]=Path("/proc",str(pid),"stat").read_text().rsplit(")",1)[1].split()[19]
        except (OSError,IndexError,UnicodeError):
            pass
    return ids

def parse_ss(data,targets,family):
    rows=[]
    for line in data.splitlines():
        parts=line.split(None,6)
        if len(parts)<7:
            continue
        proto,state,_,_,local,remote,owner=parts
        for raw in set(re.findall(r"\bpid=(\d+)\b",owner)):
            pid=int(raw)
            if pid not in targets or proto not in ("tcp","udp"):
                continue
            addr,port=split_endpoint(local)
            peer,remote_port=split_endpoint(remote)
            if proto=="tcp" and state not in ("LISTEN","ESTAB"):
                continue
            rows.append((pid,proto,addr,port,peer,remote_port,family))
    return rows

def linux(targets):
    a=linux_ids(targets)
    rows=[]
    for family in ("4","6"):
        result=subprocess.run(["/usr/bin/ss","-"+family,"-H","-n","-a","-t","-u","-p"],
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=15,check=True,
            env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
        rows+=parse_ss(result.stdout.decode("utf8","replace"),targets,family)
    b=linux_ids(targets)
    return {p:a[p] for p in a if a[p]==b.get(p)},rows

# No remote CIM session, DNS lookup, external modules or file redirection.
PS=r"""
$ErrorActionPreference='Stop'
$WarningPreference='SilentlyContinue'
$ProgressPreference='SilentlyContinue'
$ids=@(NUMERIC_PIDS)
function Read-StartTicks([int]$IdValue) {
    try { return (Get-Process -Id $IdValue -ErrorAction Stop).StartTime.ToUniversalTime().Ticks.ToString() }
    catch { return '' }
}
$before=@{}
foreach($n in $ids){ $before[$n]=Read-StartTicks $n }
$tcp=@(Get-NetTCPConnection | Where-Object { $_.OwningProcess -in $ids -and $_.State -in @('Listen','Established') } |
    ForEach-Object { @{'p'=$_.OwningProcess; 't'='tcp'; 'a'=$_.LocalAddress; 'l'=$_.LocalPort; 'r'=$_.RemoteAddress; 'q'=$_.RemotePort} })
$udp=@(Get-NetUDPEndpoint | Where-Object { $_.OwningProcess -in $ids } |
    ForEach-Object { @{'p'=$_.OwningProcess; 't'='udp'; 'a'=$_.LocalAddress; 'l'=$_.LocalPort; 'r'=''; 'q'=0} })
$alive=@{}
foreach($n in $ids){ if($before[$n] -and $before[$n] -eq (Read-StartTicks $n)){ $alive[[string]$n]=$before[$n] } }
@{alive=$alive;rows=($tcp+$udp)} | ConvertTo-Json -Depth 4 -Compress
"""

def win_rows(obj,targets):
    alive={int(p):v for p,v in obj["alive"].items() if int(p) in targets and v}
    rows=[(int(x["p"]),x["t"],x["a"],int(x["l"]),x["r"],int(x["q"]),"")
          for x in obj["rows"] if int(x["p"]) in targets]
    return alive,rows

def windows(targets):
    system=Path(os.environ["SystemRoot"])/"System32"
    ps=system/"WindowsPowerShell"/"v1.0"
    env=dict(os.environ,PSModulePath=str(ps/"Modules"),PSModuleAnalysisCachePath="NUL")
    cmd=PS.replace("NUMERIC_PIDS",",".join(str(int(n)) for n in targets))
    out=subprocess.run([str(ps/"powershell.exe"),"-NoProfile","-NonInteractive","-Command",cmd],
        env=env,cwd=system,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=25,check=True)
    return win_rows(json.loads(out.stdout.decode("utf-8-sig")),targets)

def observe(targets,count,query):
    start=stamp()
    t0=time.monotonic()
    identity={}
    aliases={}
    stats={}
    dropped=set()
    failed=0
    success=collections.Counter()
    visible=collections.Counter()
    for i in range(count):
        if i:
            time.sleep(max(0,t0+30*i-time.monotonic()))
        try:
            valid,rows=query(targets)
            seen=set()
            for pid in targets:
                if pid not in valid or identity.setdefault(pid,valid[pid])!=valid[pid]:
                    dropped.add(pid)
            for pid,proto,addr,port,peer,rport,fallback in rows:
                if pid not in targets or pid in dropped or proto not in ("tcp","udp"):
                    continue
                family,scope=classify(addr)
                family=fallback or family
                if not 1<=port<=65535 or family not in ("4","6"):
                    raise ValueError()
                if proto=="udp" or not rport:
                    seen.add((pid,"bind" if proto=="udp" else "listen",proto+family,scope,port,"-"))
                if rport:
                    _,peer_scope=classify(peer)
                    alias=aliases.setdefault(peer,"R%03d"%(len(aliases)+1))
                    seen.add((pid,"peer",proto+family,peer_scope,rport,alias))
            for pid in targets.keys()-dropped:
                success[pid]+=1
            for pid in {x[0] for x in seen}:
                visible[pid]+=1
            now=stamp()
            for k in seen:
                s=stats.setdefault(k,[0,now,now])
                s[0]+=1
                s[2]=now
        except Exception:
            failed+=1
    return {"start":start,"end":stamp(),"attempts":count,"failed":failed,
            "pidSamples":{p:success[p] for p in targets},"withSockets":dict(visible),
            "lostOrReused":sorted(dropped),"rows":[[*k,*stats[k]] for k in sorted(stats)]}

def main(args):
    try:
        if len(args)<2 or args[0] not in ("quick","full") or len(args)>13:
            raise ValueError()
        if any(not re.fullmatch("[1-9][0-9]{0,8}",s) for s in args[1:]):
            raise ValueError()
        targets=dict.fromkeys(map(int,args[1:]))
        if sys.platform not in ("win32","linux"):
            raise ValueError()
        result=observe(targets,11 if args[0]=="full" else 1,windows if os.name=="nt" else linux)
        print(json.dumps(result,separators=(",",":")))
        return 0 if any(result["pidSamples"].values()) else 1
    except Exception:
        print('{"status":"unavailable"}')
        return 2

if __name__=="__main__":
    sys.exit(main(sys.argv[1:]))
