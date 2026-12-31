"""Validate sanitized records and compare two v1 reports. Standard input only."""
import datetime
import json
import re
import sys

CLIENTS = ("gui", "fl")
KINDS = {
    "build": r"(?:app|core|helper)\.(?:version|sha256|signature|source)",
    "rights": r"(?:app|core|helper)\.(?:elevated|adminStart|service|account|caps|setuid|writable|autostart|policy|acl)",
    "extensions": r"(?:plugin|script|module|rule)\.[A-Z][0-9]{2,4}\.(?:present|enabled|source|version|sha256|autoUpdate|file|exec|network|remote|rewrite|credentials|startup|schedule)",
    "config": r"(?:coreEngine|rolling|preview|autoUpdate|mirror|allowLan|apiAuth|proxyAuth|skipSubTLS|skipNodeTLS|plainHTTP|tokenStored|secrets|backup|autoBackup|webdav|statistics|proxyOnly|debug|retentionDays|shared|configWritable|mitm|capture|skipServerTLS|ruleCount|caGenerated|systemProxy|pac|tun|dnsOverride|proxyResidual|allowInbound|multiClient)",
    "trust": r"(?:user|machine|app)\.[A-F0-9]{12}",
    "ports": r"(?:app|core|helper)\.(?:tcp|udp)[46]\.[0-9]{1,5}\.(?:loop|any|vm|lan|other|specific)",
    "network": r"(?:app|core|helper)\.(?:tcp|udp)\.(?:node|business|subscription|update|rules|probe|ipcheck|unknown|peer)\.[0-9]{1,5}",
    "events": r"(?:crash|helperRestart|portConflict|tunDenied|dnsRestore|tls|hy2|wake|proxyResidual)",
}
STATES = ("ok", "partial", "denied", "offline", "unknown", "na")
VALUES = set(("on off present absent unknown na valid unsigned invalid unverified trusted "
              "untrusted official thirdParty local mixed user admin system root other "
              "plain reversible protected encrypted network networkPlus none restricted "
              "broad automatic manual disabled stable dev custom singBox concord clashMeta").split())
GAPS = ("unknown", "na", "unverified")
VOLATILE = ("network", "events", "ports")

def require(ok):
    if not ok:
        raise ValueError("invalid or ambiguous record")

def unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj

def stamp(s):
    require(isinstance(s,str) and re.fullmatch(r'[0-9T:+Z.-]{16,35}',s) and 'T' in s)
    t = datetime.datetime.fromisoformat(s.replace("Z","+00:00"))
    require(t.tzinfo is not None)
    return t

def validate(r):
    require(type(r) is dict and set(r) == {"v","scope","os","level","time","samples","clients"})
    require(type(r["v"]) is int and r["v"] == 1)
    require(re.fullmatch(r"D[0-9]{2,4}-U[0-9]{2,4}",r["scope"]))
    require(r["os"] in ("windows","ubuntu","ubuntu-vm","wsl"))
    require(r["level"] in ("standard","elevated","unknown"))
    stamp(r["time"])
    require(type(r["samples"]) is int and 0 <= r["samples"] <= 1000)
    require(type(r["clients"]) is dict and 0<len(r["clients"])<=2)
    for c,sections in r["clients"].items():
        require(c in CLIENTS and type(sections) is dict and set(sections)==set(KINDS))
        for group, pair in sections.items():
            require(type(pair) is list and len(pair)==2)
            status, data = pair
            require(status in STATES and type(data) is dict and len(data)<=1500)
            require(status in ("ok","partial") or not data)
            if status=="ok" and group in ("build","rights","config"):
                require(bool(data))
            if (status=="ok" or data) and group in ("ports","network"):
                require(r["samples"]>0)
            for k,val in data.items():
                require(re.fullmatch(KINDS[group],k))
                if group in ("ports","network"):
                    require(0<int(k.split('.')[2 if group=="ports" else 3])<=65535)
                if k=="coreEngine":
                    require(val in ("singBox","concord","clashMeta","other","unknown"))
                elif k.endswith(".sha256"):
                    require(val=="unknown" or re.fullmatch("[a-f0-9]{64}",val))
                elif k.endswith(".version"):
                    require(val=="unknown" or re.fullmatch(r"v?\d{1,5}(?:\.\d{1,8}){1,4}(?:[-+](?:dev|rc|beta|alpha|pre|\d{1,10})[.0-9-]*)?",val))
                elif group=="events" or k in ("retentionDays","ruleCount"):
                    require(val=="unknown" or (type(val) is int and 0<=val<=10000000))
                elif group in ("network","ports","trust") or k.endswith(".present"):
                    require(val=="present")
                else:
                    require(val in VALUES)
            if group=="extensions":
                for k in data:
                    require(k.rsplit(".",1)[0]+".present" in data)
    return r

def compare(before,after):
    validate(after)
    if before is None:
        return {"mode":"first","changes":[]}
    validate(before)
    if (before["scope"],before["os"])!=(after["scope"],after["os"]):
        return {"mode":"scope-mismatch","changes":[]}
    require(stamp(before["time"])<stamp(after["time"]))
    level = before["level"]!=after["level"] or after["level"]=="unknown"
    rows=[]
    gaps=[]
    if level:
        rows.append(["coverage","level",before["level"],after["level"]])
    if before["samples"]!=after["samples"]:
        rows.append(["coverage","samples",before["samples"],after["samples"]])
    for c in CLIENTS:
        a,b=before["clients"].get(c),after["clients"].get(c)
        if not a and not b:
            continue
        if not a or not b:
            rows.append(["coverage",c,bool(a),bool(b)])
            continue
        for g in KINDS:
            sa,x=a[g]
            sb,y=b[g]
            path=c+"."+g
            if sb not in ("ok","na"):
                gaps.append([path,sb])
            if sa!=sb:
                rows.append(["coverage",path,sa,sb])
            if sa not in ("ok","partial") or sb not in ("ok","partial"):
                continue
            for k in sorted(x.keys()|y.keys()):
                old,new=x.get(k),y.get(k)
                if old==new:
                    continue
                if g=="extensions" and not k.endswith(".present"):
                    base=k.rsplit(".",1)[0]+".present"
                    if base not in x or base not in y:
                        if base not in x and not level and sa==sb=="ok":
                            rows.append(["new-detail",path+"."+k,None,new])
                        continue
                if level or old in GAPS or new in GAPS:
                    label="uncertain"
                elif old is None or new is None:
                    closed=sa==sb=="ok" and (g in ("trust","ports","network") or k.endswith(".present"))
                    if not closed:
                        label="uncertain"
                    elif g in VOLATILE:
                        label="observed-now" if new else "not-observed"
                    else:
                        label="added" if new else "missing"
                elif g in VOLATILE:
                    label="observation"
                else:
                    label="changed"
                rows.append([label,path+"."+k,old,new])
    return {"mode":"review","changes":rows,"gaps":gaps}

def history_compare(records):
    """Select the newest earlier report separately for each requested client."""
    require(set(records)=={"current","history"} and type(records["history"]) is list)
    now=validate(records["current"])
    end=stamp(now["time"])
    history=[validate(r) for r in records["history"]]
    output={}
    for client,sections in now["clients"].items():
        candidates=[(stamp(r["time"]),r) for r in history
                    if r["scope"]==now["scope"] and r["os"]==now["os"]
                    and client in r["clients"] and stamp(r["time"])<end]
        if not candidates:
            output[client]={"mode":"no-match","changes":[]}
            continue
        latest=max(t for t,_ in candidates)
        matches=[r for t,r in candidates if t==latest]
        if len(matches)!=1:
            output[client]={"mode":"ambiguous","changes":[]}
            continue
        old=matches[0]
        result=compare(dict(old,clients={client:old["clients"][client]}),
                       dict(now,clients={client:sections}))
        output[client]=dict(result,baseline=old["time"])
    return {"mode":"history","results":output}

def main():
    try:
        raw=sys.stdin.buffer.read(1048577)
        require(len(raw)<=1048576)
        records=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique)
        if type(records) is dict:
            result=history_compare(records)
        else:
            require(type(records) is list and len(records)==2)
            result=compare(*records)
        print(json.dumps(result,ensure_ascii=True,separators=(',',':')))
    except Exception:
        print('{"mode":"invalid","changes":[]}')
        return 2
    return 0

if __name__=="__main__":
    sys.exit(main())
