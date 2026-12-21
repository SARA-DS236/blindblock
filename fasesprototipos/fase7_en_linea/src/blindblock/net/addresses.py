"""Direcciones de esta computadora que otro jugador puede usar para conectarse, ya clasificadas."""
import ipaddress


def classify(ip):
    """Devuelve 'lan', 'radmin', 'vpn', 'skip' según el tipo de dirección IPv4."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return "skip"
    if addr.version != 4 or addr.is_loopback or addr.is_link_local or addr.is_multicast or addr.is_unspecified:
        return "skip"
    if addr in ipaddress.ip_network("26.0.0.0/8"):            # el rango que usa Radmin VPN
        return "radmin"
    if addr in ipaddress.ip_network("100.64.0.0/10"):         # CGNAT y VPN tipo Tailscale
        return "vpn"
    if addr.is_private:
        return "lan"
    return "skip"                                             # una dirección pública no sirve en este modo


def local_addresses(interfaces=None):
    """Lista de (tipo, ip) ordenada: red local, Radmin, otras VPN. 'interfaces' se puede inyectar en pruebas."""
    if interfaces is None:
        try:
            import psutil
            interfaces = {name: [a.address for a in addrs if a.family.name == "AF_INET"]
                          for name, addrs in psutil.net_if_addrs().items()}
        except Exception:                                     # noqa: BLE001
            interfaces = {}
    found = []
    for ips in interfaces.values():
        for ip in ips:
            kind = classify(ip)
            if kind != "skip" and (kind, ip) not in found:
                found.append((kind, ip))
    order = {"lan": 0, "radmin": 1, "vpn": 2}
    return sorted(found, key=lambda x: (order[x[0]], x[1]))
