from __future__ import annotations

from datetime import datetime
import os
import platform
import shutil
import socket
import time
from importlib import import_module
from typing import Any


def _psutil() -> Any | None:
    try:
        return import_module("psutil")
    except ImportError:
        return None


def _mem_status() -> dict[str, Any]:
    psutil = _psutil()
    if psutil is None:
        return {
            "cpu": {"usagePercent": None},
            "memory": {
                "totalBytes": None,
                "usedBytes": None,
                "availableBytes": None,
                "usagePercent": None,
            },
            "battery": {"percent": None, "isCharging": None, "hasBattery": False},
        }
    memory = psutil.virtual_memory()
    battery = psutil.sensors_battery()
    cpu = psutil.cpu_percent(interval=0.1)
    return {
        "cpu": {"usagePercent": round(cpu, 1)},
        "memory": {
            "totalBytes": memory.total,
            "usedBytes": memory.used,
            "availableBytes": memory.available,
            "usagePercent": round(memory.percent, 1),
        },
        "battery": {
            "percent": round(battery.percent, 1) if battery else None,
            "isCharging": battery.power_plugged if battery else None,
            "hasBattery": battery is not None,
        },
    }


def _storage_volumes() -> list[dict[str, Any]]:
    psutil = _psutil()
    mounts: set[str] = set()
    if psutil is not None:
        for partition in psutil.disk_partitions(all=False):
            if os.name == "nt" and "cdrom" in partition.opts.lower():
                continue
            mounts.add(partition.mountpoint)
    if not mounts:
        mounts.add(os.path.abspath("C:\\" if os.name == "nt" else "/"))

    volumes: list[dict[str, Any]] = []
    for mount in sorted(mounts):
        try:
            usage = shutil.disk_usage(mount)
        except OSError:
            continue
        volumes.append({
            "mount": mount,
            "totalBytes": usage.total,
            "usedBytes": usage.used,
            "freeBytes": usage.free,
            "usagePercent": round((usage.used / usage.total) * 100, 1) if usage.total else None,
        })
    return volumes


def _format_bytes(value: int | None) -> str:
    if value is None:
        return "Unavailable"
    return f"{value / (1024 ** 3):.1f} GB"


def _windows_hardware_details() -> dict[str, str]:
    if os.name != "nt":
        return {}
    try:
        winreg = import_module("winreg")
    except ImportError:
        return {}

    details: dict[str, str] = {}
    registry_values = (
        (
            r"HARDWARE\DESCRIPTION\System\BIOS",
            {
                "SystemManufacturer": "manufacturer",
                "SystemProductName": "model",
            },
        ),
        (
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            {"ProcessorNameString": "processor"},
        ),
    )
    for key_path, names in registry_values:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                for value_name, detail_name in names.items():
                    try:
                        value, _ = winreg.QueryValueEx(key, value_name)
                    except OSError:
                        continue
                    if isinstance(value, str) and value.strip():
                        details[detail_name] = value.strip()
        except OSError:
            continue
    return details


def get_system_info_answer() -> str:
    metrics = _mem_status()
    cpu = metrics["cpu"]["usagePercent"]
    memory = metrics["memory"]
    battery = metrics["battery"]
    psutil = _psutil()
    hardware = _windows_hardware_details()
    cpu_name = hardware.get("processor") or platform.processor().strip() or "Unavailable"
    core_count = psutil.cpu_count(logical=False) if psutil else None
    logical_count = psutil.cpu_count(logical=True) if psutil else None
    cpu_usage = f"{cpu}%" if cpu is not None else "Unavailable"
    memory_usage = (
        f"{memory['usagePercent']}%"
        if memory["usagePercent"] is not None
        else "Unavailable"
    )
    lines = [
        "Here are the laptop details reported by this computer:",
        f"Device: {' '.join(value for value in (hardware.get('manufacturer'), hardware.get('model')) if value) or 'Unavailable'}",
        f"Operating system: {platform.system()} {platform.release()} ({platform.machine()})",
        f"OS version: {platform.version()}",
        f"Processor: {cpu_name}",
        f"CPU cores: {core_count if core_count is not None else 'Unavailable'} physical, "
        f"{logical_count if logical_count is not None else 'Unavailable'} logical",
        f"Current CPU usage: {cpu_usage}",
        f"Memory: {_format_bytes(memory['usedBytes'])} used of {_format_bytes(memory['totalBytes'])} "
        f"({memory_usage}); "
        f"{_format_bytes(memory['availableBytes'])} available",
        f"Python runtime: {platform.python_version()}",
    ]
    volumes = _storage_volumes()
    if volumes:
        lines.append("Storage:")
        for volume in volumes:
            percent = volume["usagePercent"]
            lines.append(
                f"- {volume['mount']}: {_format_bytes(volume['usedBytes'])} used of "
                f"{_format_bytes(volume['totalBytes'])} "
                f"({f'{percent}%' if percent is not None else 'usage unavailable'}), "
                f"{_format_bytes(volume['freeBytes'])} free"
            )
    else:
        lines.append("Storage: unavailable")
    if battery["hasBattery"]:
        charging = "charging" if battery["isCharging"] else "not charging"
        lines.append(f"Battery: {battery['percent']}%, {charging}")
    else:
        lines.append("Battery: no battery detected")
    lines.append("These are live readings from the local operating system; CPU and battery values can change.")
    return "\n".join(lines)


def get_system_status() -> dict[str, Any]:
    mem = _mem_status()
    usage = mem["memory"]
    battery = mem["battery"]

    if os.name == "nt":
        drive = os.path.abspath("C:\\")
    else:
        drive = os.path.abspath("/")
    try:
        disk = shutil.disk_usage(drive)
        storage_usage = round((disk.used / disk.total) * 100, 1) if disk.total else 0.0
    except OSError:
        storage_usage = None

    def fmt_gb(value: int | None) -> str:
        if value is None:
            return "Unavailable"
        return f"{value / (1024 ** 3):.1f} GB"

    ram = usage
    return {
        "status": "online",
        "system": {
            "cpu": f"{mem['cpu']['usagePercent']}%" if mem['cpu']['usagePercent'] is not None else "Unavailable",
            "ram": f"{fmt_gb(ram['usedBytes'])} / {fmt_gb(ram['totalBytes'])}",
            "storage": f"{storage_usage}% used" if storage_usage is not None else "Unavailable",
            "os": f"{platform.system()} {platform.release()}",
            "battery": battery,
        },
    }


def _format_uptime(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "Unavailable"
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def get_top_processes(limit: int = 10) -> list[dict[str, Any]]:
    psutil = _psutil()
    if psutil is None:
        return []
    processes: list[dict[str, Any]] = []
    for proc in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            info = proc.info
            mem_info = info.get("memory_info")
            rss_mb = round(mem_info.rss / (1024 ** 2), 1) if mem_info else 0.0
            processes.append({
                "pid": info.get("pid"),
                "name": info.get("name") or "Unknown",
                "memoryMb": rss_mb,
            })
        except (OSError, Exception):
            continue
    processes.sort(key=lambda item: float(item.get("memoryMb") or 0.0), reverse=True)
    return processes[:limit]


def get_network_interfaces() -> dict[str, Any]:
    psutil = _psutil()
    hostname = socket.gethostname()
    if psutil is None:
        return {"hostname": hostname, "interfaces": [], "bytesSentMb": None, "bytesRecvMb": None}

    stats = psutil.net_if_stats()
    addrs = psutil.net_if_addrs()
    io = psutil.net_io_counters()
    interfaces: list[dict[str, Any]] = []
    for name, addr_list in addrs.items():
        if_stat = stats.get(name)
        ipv4 = [
            addr.address
            for addr in addr_list
            if addr.family == socket.AF_INET and not addr.address.startswith("127.")
        ]
        if not ipv4 and not (if_stat and if_stat.isup):
            continue
        interfaces.append({
            "name": name,
            "isUp": bool(if_stat.isup) if if_stat else False,
            "speedMbps": if_stat.speed if if_stat and if_stat.speed else None,
            "ipv4": ipv4,
        })
    return {
        "hostname": hostname,
        "interfaces": interfaces[:8],
        "bytesSentMb": round(io.bytes_sent / (1024 ** 2), 1) if io else None,
        "bytesRecvMb": round(io.bytes_recv / (1024 ** 2), 1) if io else None,
    }


def get_uptime_info() -> dict[str, Any]:
    psutil = _psutil()
    if psutil is None:
        return {"uptime": "Unavailable", "bootTime": None}
    try:
        boot_ts = psutil.boot_time()
        uptime_secs = max(0.0, time.time() - boot_ts)
        boot_iso = datetime.fromtimestamp(boot_ts).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        return {"uptime": _format_uptime(uptime_secs), "bootTime": boot_iso}
    except OSError:
        return {"uptime": "Unavailable", "bootTime": None}


def get_running_processes_answer() -> str:
    processes = get_top_processes(limit=10)
    uptime = get_uptime_info()
    if not processes:
        return "Process telemetry is unavailable because psutil could not inspect running processes."
    lines = [
        f"Top {len(processes)} active processes by memory (System uptime: {uptime['uptime']}):"
    ]
    for proc in processes:
        lines.append(f"- {proc['name']} (PID {proc['pid']}): {proc['memoryMb']} MB RAM")
    return "\n".join(lines)


def get_network_status_answer() -> str:
    net = get_network_interfaces()
    lines = [f"Network diagnostics for host '{net['hostname']}':"]
    if net["interfaces"]:
        for iface in net["interfaces"]:
            state = "UP" if iface["isUp"] else "DOWN"
            ips = ", ".join(iface["ipv4"]) if iface["ipv4"] else "No non-loopback IPv4"
            speed = f" · {iface['speedMbps']} Mbps" if iface["speedMbps"] else ""
            lines.append(f"- {iface['name']}: {state}{speed} · {ips}")
    else:
        lines.append("- No active external network interfaces detected.")
    if net["bytesSentMb"] is not None and net["bytesRecvMb"] is not None:
        lines.append(f"Session I/O: {net['bytesRecvMb']} MB received / {net['bytesSentMb']} MB sent.")
    return "\n".join(lines)


def get_extended_system_details() -> dict[str, Any]:
    mem = _mem_status()
    psutil = _psutil()
    hardware = _windows_hardware_details()
    uptime = get_uptime_info()
    return {
        "status": "online",
        "device": " ".join(v for v in (hardware.get("manufacturer"), hardware.get("model")) if v) or "Local Workstation",
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "processor": hardware.get("processor") or platform.processor().strip() or "Unavailable",
        "cpuCores": {
            "physical": psutil.cpu_count(logical=False) if psutil else None,
            "logical": psutil.cpu_count(logical=True) if psutil else None,
        },
        "cpuPercent": mem["cpu"]["usagePercent"],
        "memory": {
            "used": _format_bytes(mem["memory"]["usedBytes"]),
            "total": _format_bytes(mem["memory"]["totalBytes"]),
            "available": _format_bytes(mem["memory"]["availableBytes"]),
            "percent": mem["memory"]["usagePercent"],
        },
        "battery": mem["battery"],
        "uptime": uptime["uptime"],
        "bootTime": uptime["bootTime"],
        "pythonVersion": platform.python_version(),
        "volumes": _storage_volumes(),
        "network": get_network_interfaces(),
        "topProcesses": get_top_processes(limit=10),
    }
