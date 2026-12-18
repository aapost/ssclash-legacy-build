#!/usr/bin/env python3
"""Exercise the actual packaged helper with isolated simulated netlink state."""
import os, pathlib, sys, tempfile, subprocess, hashlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import build
_,_,pkg=build.read_ipk(pathlib.Path(sys.argv[1]))
data=build.read_tar(pkg["data.tar.gz"]);control=build.read_tar(pkg["control.tar.gz"])
rules=build.member(data,"opt/clash/bin/clash-rules").decode()
hot=build.member(data,"etc/hotplug.d/iface/40-clash").decode()
helper=build.member(data,build.V6).decode()
postrm=build.member(control,"postrm")
assert "for family_chain in mangle proxy output" in rules
assert "/usr/sbin/ssclash-v6 start" in rules and "/usr/sbin/ssclash-v6 stop" in rules
assert "if ! /usr/sbin/ssclash-v6 start; then" in rules
assert 'stop && start' not in rules
# Never run actual REMOVE script outside a router.
guard=postrm.splitlines(keepends=True)[:3]
subprocess.run(["sh","-s","upgrade","4.7.1-r5"],input=b"".join(guard)+b"exit 42\n",check=True)
print("PASS guarded postrm on upgrade; IPv6 hooks present")
with tempfile.TemporaryDirectory() as td:
    t=pathlib.Path(td)
    opt=t/"opt";opt.mkdir()
    temp=t/"tmp";temp.mkdir()
    sysnet=t/"sys";(sysnet/"br-lan"/"bridge").mkdir(parents=True)
    (sysnet/"wwan0"/"bridge").mkdir(parents=True)
    cfg=opt/"config.yaml"
    good="""mode: rule
ipv6: true
tproxy-port: 7894
routing-mark: 2 # preserve loop prevention
dns:
  enable: true
  ipv6: true
  enhanced-mode: fake-ip
  fake-ip-range6: 'fd42:5353:636c::1/64'
  nameserver:
    - https://example.com/dns-query
listeners:
  - name: ssclash-ipv6
    type: tproxy
    listen: "::1"
    port: 7895
    udp: true
proxies: []
"""
    cfg.write_text(good)
    (opt/"settings").write_text("INTERFACE_MODE=explicit\nPROXY_MODE=mixed\n")
    prog=t/"v6"
    prog.write_text(helper.replace("/opt/clash",str(opt)).replace("/tmp/clash",str(temp)).replace("/sys/class/net",str(sysnet)))
    b=t/"bin";b.mkdir()
    def mock(name,code):
        p=b/name;p.write_text("#!/bin/sh\n"+code+"\n");p.chmod(0o755)
    mock("logger","exit 0")
    mock("ip",r'''
printf '%s\n' "ip $*" >> "$MOCK/log"
case "$*" in
  "-4 route show default"|"-6 route show default") echo 'default dev wwan0';;
  "-6 rule show") [ ! -f "$MOCK/rule" ] || cat "$MOCK/rule";;
  "-6 route show table 166") [ ! -f "$MOCK/route" ] || cat "$MOCK/route";;
  "-6 route add local ::/0 dev lo table 166") echo 'local default dev lo' > "$MOCK/route";;
  "-6 rule add pref 1066 fwmark 0x66/0xffffffff table 166") echo '1066: from all fwmark 0x66 lookup 166' > "$MOCK/rule";;
  "-6 route del local ::/0 dev lo table 166") rm -f "$MOCK/route";;
  "-6 rule del pref 1066 fwmark 0x66/0xffffffff table 166") rm -f "$MOCK/rule";;
  *) exit 1;;
esac''')
    mock("nft",r'''
printf '%s\n' "nft $*" >> "$MOCK/log"
case "$1" in
  list) [ -f "$MOCK/nft" ] && cat "$MOCK/nft";;
  delete) rm -f "$MOCK/nft";;
  -c) [ "${FAIL_CHECK:-0}" = 0 ] || exit 1; cp "$3" "$MOCK/batch";;
  -f) [ "${FAIL_BATCH:-0}" = 0 ] || exit 1; cp "$2" "$MOCK/nft";;
  *) exit 1;;
esac''')
    state=t/"state";state.mkdir()
    env=dict(os.environ,PATH=str(b)+":"+os.environ["PATH"],MOCK=str(state))
    def run(*args,ok=True,extra={}):
        p=subprocess.run(["sh",str(prog),*args],env=dict(env,**extra),capture_output=True,text=True)
        assert (p.returncode==0)==ok,(args,p.returncode,p.stdout,p.stderr)
        return p.stdout
    def clean():
        assert not any((state/f).exists() for f in ("route","rule","nft")),list(state.iterdir())
        assert not (temp/"legacy-v03-v6-owned").exists()
    run("start");clean();print("PASS default disabled, no IPv6 routes")
    run("configure","br-lan")
    cfg.write_text(good.replace("ipv6: true","ipv6: false",1))
    run("start",ok=False);clean()
    cfg.write_text(good.replace('listen: "::1"','listen: "::"'))
    run("start",ok=False);clean()
    cfg.write_text(good)
    run("start",extra={"FAIL_CHECK":"1"},ok=False);clean()
    run("start",extra={"FAIL_BATCH":"1"},ok=False);clean()
    print("PASS wrong config/listener, kernel check or nft failure: rollback")
    (state/"rule").write_text("1066: from all lookup 200\n")
    run("start",ok=False);assert (state/"rule").exists()
    (state/"rule").unlink()
    run("configure","wwan0")
    run("start",ok=False);clean()
    run("configure","br-lan")
    run("start");assert all((state/f).exists() for f in ("nft","route","rule"))
    nft=(state/"nft").read_text()
    assert nft.count('ip6 daddr fd42:5353:636c::/64')==3
    assert "tproxy to [::1]:7895" in nft and "meta l4proto tcp" in nft and "meta l4proto udp" in nft
    assert 'iifname "br-lan"' in nft and 'wwan0' not in nft
    assert "counter drop" in nft
    run("start");run("status");run("stop");clean()
    run("start");run("disable");clean();assert not (opt/".legacy-v03-ipv6").exists()
    print("PASS dedicated family table, selected LAN, fake-range only, restart and disable")
    # Verify hotplug unchanged signature and real WAN events only.
    h=hot.replace("/tmp/clash",str(temp)).replace("/opt/clash/config.yaml",str(cfg)).replace("/opt/clash/bin/clash-rules update","fake_rules update")
    mock("pgrep","exit 0");mock("sleep","exit 0")
    mock("curl",'echo CURL >> "$MOCK/log"; echo "{}"; exit 0')
    mock("fake_rules",'echo REFRESH >> "$MOCK/log"')
    (temp/"legacy-v03-route4").write_text(hashlib.md5(b"default dev wwan0\n").hexdigest()+"\n")
    for iface,device in [("lan","br-lan"),("wan6","wwan0"),("wan","wwan0")]:
        (state/"log").write_text("")
        subprocess.run(["sh","-c",h],env=dict(env,ACTION="ifup",INTERFACE=iface,DEVICE=device),check=True)
        assert "CURL" not in (state/"log").read_text()
    (temp/"legacy-v03-route4").write_text("different\n")
    subprocess.run(["sh","-c",h],env=dict(env,ACTION="ifup",INTERFACE="wan",DEVICE="wwan0"),check=True)
    assert "REFRESH" in (state/"log").read_text()
    print("PASS LAN/TUN events and unchanged IPv4 routes ignored; changed IPv4 refreshes")
print("ALL V0.3 MOCK TESTS PASSED (no real nft kernel test)")
