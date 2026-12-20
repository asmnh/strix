#!/bin/sh
# Runs only in the dedicated DinD network namespace, before the Docker API exists.
set -efu

fail() { echo "Boundary network: $1" >&2; exit 1; }

[ -f /.dockerenv ] && [ "${1:-}" = "--host=unix:///run/strix-dind/docker.sock" ] ||
    fail "expected the dedicated Compose daemon"

# Only numeric addresses and ports reach iptables. No DNS names, port ranges,
# service names, config file evaluation or shell expansion of operator data.
awk '
function number(s, max) {
    return s ~ /^(0|[1-9][0-9]*)$/ && s+0 <= max
}
function address(s,    a,i) {
    if (split(s,a,"[.]") != 4) return 0
    for (i=1;i<=4;i++) if (!number(a[i],255)) return 0
    return 1
}
function grants(s,    a,b,i,n) {
    n=split(s,a," ")
    for (i=1;i<=n;i++) {
        if (split(a[i],b,":") != 2 || !address(b[1]) ||
            !number(b[2],65535) || b[2]+0 < 1) return 0
    }
    return 1
}
BEGIN {
    port=ENVIRON["STRIX_VIEWER_PORT"]
    if (!number(port,65535) || port+0 < 1024 || port+0 == 48080) exit 1
    if (!address(ENVIRON["STRIX_RESOLVER_IPV4"]) ||
        !address(ENVIRON["STRIX_GATEWAY_IPV4"])) exit 1
    if (!grants(ENVIRON["STRIX_CONTROLLER_TCP"]) ||
        !grants(ENVIRON["STRIX_SANDBOX_TCP"])) exit 1
    n=split(ENVIRON["STRIX_DENY_CIDRS"],nets," ")
    for (i=1;i<=n;i++) {
        if (split(nets[i],p,"/") != 2 || !address(p[1]) || !number(p[2],32)) exit 1
    }
}' </dev/null || fail "invalid IPv4, TCP service, denied prefix or viewer port"

host=$STRIX_GATEWAY_IPV4
dns=$STRIX_RESOLVER_IPV4
port=$STRIX_VIEWER_PORT
[ "$host" != "$dns" ] || fail "use a dedicated resolver"
[ "$(getent ahostsv4 host.docker.internal | awk 'NR==1 {print $1}')" = "$host" ] ||
    fail "unexpected host.docker.internal mapping"
bridge=$(ip -4 route show default | awk '$1=="default" && $2=="via" && $4=="dev" && $5=="eth0" {print $3}')
[ -n "$bridge" ] || fail "missing external bridge"
[ "$bridge" != "$host" ] || fail "host exception would expose the whole bridge gateway"

# Docker manages the filter and nat tables. Apply independent checks in mangle,
# including locally generated traffic and nested traffic before masquerading.
rule() { iptables -w 5 -t mangle "$@"; }
for chain in INPUT OUTPUT FORWARD; do
    ip6tables -w 5 -t mangle -P "$chain" DROP
done
ip6tables -w 5 -t mangle -A INPUT -i lo -j ACCEPT
ip6tables -w 5 -t mangle -A OUTPUT -o lo -j ACCEPT

rule -N STX_IN
rule -A STX_IN -i lo -j RETURN
rule -A STX_IN -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
rule -A STX_IN -i eth0 -s "$bridge" -p tcp --dport "$port" -j RETURN
rule -A STX_IN -j DROP
rule -I INPUT 1 -j STX_IN

rule -N STX_OUT
rule -A STX_OUT -o lo -j RETURN
rule -A STX_OUT -o docker0 -p tcp --dport 48080 -j RETURN
rule -A STX_OUT -o eth0 -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
rule -N STX_FWD
rule -A STX_FWD -i eth0 -o docker0 -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
rule -A STX_FWD ! -i docker0 -j DROP

for chain in STX_OUT STX_FWD; do
    rule -A "$chain" ! -o eth0 -j DROP
    for protocol in tcp udp; do
        rule -A "$chain" -d "$dns" -p "$protocol" --dport 53 -j RETURN
        rule -A "$chain" -p "$protocol" --dport 53 -j DROP
        rule -A "$chain" -p "$protocol" --dport 853 -j DROP
    done
    rule -A "$chain" -d "$dns" -j DROP
    rule -A "$chain" -d "$bridge" -j DROP
    rule -A "$chain" -d 169.254.0.0/16 -j DROP
    rule -A "$chain" -d 100.100.100.200/32 -j DROP
    rule -A "$chain" -d 168.63.129.16/32 -j DROP

    # A service listed for just one role stays private even on the accepted
    # host gateway or a publicly numbered network. List it twice to share it.
    if [ "$chain" = STX_OUT ]; then
        grants=$STRIX_CONTROLLER_TCP
        other=$STRIX_SANDBOX_TCP
    else
        grants=$STRIX_SANDBOX_TCP
        other=$STRIX_CONTROLLER_TCP
        rule -A "$chain" -d "$host" -p tcp --dport "$port" -j DROP
    fi
    for service in $grants; do
        rule -A "$chain" -d "${service%:*}" -p tcp --dport "${service#*:}" -j RETURN
    done
    for service in $other; do
        rule -A "$chain" -d "${service%:*}" -p tcp --dport "${service#*:}" -j DROP
    done
    rule -A "$chain" -d "$host" -j RETURN
    for net in $STRIX_DENY_CIDRS 0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 \
        172.16.0.0/12 192.0.0.0/24 192.0.2.0/24 192.88.99.0/24 192.168.0.0/16 \
        198.18.0.0/15 198.51.100.0/24 203.0.113.0/24 224.0.0.0/4 240.0.0.0/4; do
        rule -A "$chain" -d "$net" -j DROP
    done
    rule -A "$chain" -j RETURN
done
rule -I OUTPUT 1 -j STX_OUT
rule -I FORWARD 1 -j STX_FWD

exec /usr/local/bin/dockerd "$@" --dns="$dns" --host-gateway-ip="$host" \
    --icc=false --label=io.strix.dind.network=filtered-v1
