"""ipaddress with IPv4 addresses, networks and interfaces."""
import ipaddress
from ipaddress import IPv4Address, IPv4Interface, IPv4Network, ip_address, ip_interface, ip_network


def show(name, f):
    try:
        print(name, f())
    except (ValueError, TypeError, IndexError, AttributeError) as e:
        print(name, type(e).__name__, e)


texts = ["192.168.0.1", "0.0.0.0", "255.255.255.255", "127.0.0.1", "10.1.2.3", "8.8.8.8", "224.0.0.1", "169.254.1.1", "100.64.0.1",
         "172.31.255.255", "172.32.0.0", "192.0.0.9", "192.0.0.170", "198.19.0.1", "203.0.113.7", "240.0.0.1"]
for t in texts:
    a = ip_address(t)
    print(a, repr(a), int(a), a.packed, a.reverse_pointer, a.is_private, a.is_global, a.is_loopback, a.is_multicast, a.is_reserved,
          a.is_link_local, a.is_unspecified, a.version, a.max_prefixlen, a.compressed, a.exploded)
for bad in ["", "1.2.3", "1.2.3.4.5", "1.2.3.256", "1.2.3.04", "1.2.3.x", "1..2.3", "1.2.3.4567", "1.2.3.4/8", " 1.2.3.4", "hello"]:
    show("bad", lambda: IPv4Address(bad))
    show("any", lambda: ip_address(bad))
    show("net", lambda: IPv4Network(bad))
show("int", lambda: (IPv4Address(3232235521), ip_address(1), IPv4Address(b"\x01\x02\x03\x04")))
show("negative", lambda: IPv4Address(-1))
show("large", lambda: IPv4Address(2**32))
show("bytes", lambda: IPv4Address(b"abc"))

a, b = IPv4Address("10.0.0.1"), IPv4Address("10.0.0.200")
print(a < b, a <= b, a > b, a >= b, a == b, a != b, a == IPv4Address("10.0.0.1"), a == "10.0.0.1", a + 300, b - 5, int(b) - int(a))
show("add", lambda: IPv4Address("255.255.255.255") + 1)
show("order", lambda: a < 5)
print(sorted([b, a, IPv4Address("9.9.9.9")]), len({a, b, IPv4Address("10.0.0.1")}), f"{a:>12s}|{b}|")
show("format", lambda: f"{a:>12}")

for t in ["192.168.0.0/24", "10.0.0.0/8", "0.0.0.0/0", "1.2.3.4", "1.2.3.4/32", "1.2.3.4/31", "192.168.4.0/255.255.252.0",
          "192.168.4.0/0.0.3.255", "224.0.0.0/4", "172.16.0.0/12", "100.64.0.0/10"]:
    n = ip_network(t)
    print(n, repr(n), n.network_address, n.broadcast_address, n.netmask, n.hostmask, n.num_addresses, n.prefixlen, n.with_netmask,
          n.with_hostmask, n.with_prefixlen, n.is_private, n.is_global, n.is_multicast, n.is_loopback, n.is_unspecified, n[0], n[-1])
for bad in ["192.168.0.1/24", "192.168.0.0/33", "192.168.0.0/255.0.255.0", "1.2.3.0/24/1", "1.2.3.0/", "1.2.3.0/-1", "1.2.3.0/a"]:
    show("net", lambda: IPv4Network(bad))
    show("any", lambda: ip_network(bad))
print(ip_network("192.168.0.77/24", strict=False), IPv4Network(("10.0.0.0", 8)), IPv4Network((167772160, "255.0.0.0")), IPv4Network(5))

n = ip_network("192.168.1.0/29")
print(list(n), list(n.hosts()), [str(h) for h in ip_network("1.1.1.0/31").hosts()], list(ip_network("1.1.1.1/32").hosts()))
print(ip_address("192.168.1.7") in n, ip_address("192.168.1.8") in n, ip_network("192.168.1.0/30") in n)
show("index", lambda: n[8])
show("index", lambda: n[-9])
print([str(s) for s in n.subnets()], [str(s) for s in n.subnets(new_prefix=31)], [str(s) for s in n.subnets(3)], n.supernet(), n.supernet(5),
      n.supernet(new_prefix=8))
show("subnets", lambda: list(n.subnets(4)))
show("subnets", lambda: list(n.subnets(new_prefix=20)))
show("subnets", lambda: list(n.subnets(2, new_prefix=31)))
show("supernet", lambda: n.supernet(30))
show("supernet", lambda: n.supernet(new_prefix=30))
big = ip_network("192.0.0.0/8")
print(n.subnet_of(big), big.supernet_of(n), big.subnet_of(n), n.overlaps(big), n.overlaps(ip_network("10.0.0.0/8")), n.compare_networks(big),
      big < n, big == n, hash(n) == hash(ip_network("192.168.1.0/29")))
print([str(x) for x in ip_network("192.0.2.0/28").address_exclude(ip_network("192.0.2.1/32"))])
show("exclude", lambda: list(n.address_exclude(big)))
print(sorted([n, big, ip_network("192.168.1.0/24")]))

i = ip_interface("192.168.1.5/24")
print(i, repr(i), i.ip, i.network, i.netmask, i.hostmask, i.with_netmask, i.with_hostmask, i.is_private, int(i), i == IPv4Interface("192.168.1.5/24"),
      i == ip_address("192.168.1.5"), IPv4Interface("1.2.3.4"), i < ip_interface("192.168.2.1/24"), i in i.network)
print(list(ipaddress.summarize_address_range(ip_address("192.0.2.0"), ip_address("192.0.2.130"))))
show("range", lambda: list(ipaddress.summarize_address_range(b, a)))
print(list(ipaddress.summarize_address_range(ip_address(0), ip_address("255.255.255.255"))))
print(list(ipaddress.collapse_addresses([ip_network("192.0.2.0/25"), ip_network("192.0.2.128/25"), ip_address("10.0.0.1"), ip_address("10.0.0.0"),
                                         ip_network("10.0.0.0/30"), ip_network("192.0.2.64/26")])))
print(ipaddress.v4_int_to_packed(1), isinstance(i, IPv4Address), type(n).__name__, issubclass(ipaddress.AddressValueError, ValueError))
