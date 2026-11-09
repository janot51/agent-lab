"""Ecriture CFB minimale pour fabriquer des .msg de test (pas de dependance GPL)."""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

_MAGIC = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
_ENDOFCHAIN = 0xFFFFFFFE
_FREESECT = 0xFFFFFFFF
_FATSECT = 0xFFFFFFFD
_STGTY_ROOT = 5
_STGTY_STORAGE = 1
_STGTY_STREAM = 2
_SECTOR = 512
_DIR_ENTRY = 128


def _pack_dir(
    name: str,
    entry_type: int,
    left: int,
    right: int,
    child: int,
    start: int,
    size: int,
) -> bytes:
    name_u16 = (name + "\x00").encode("utf-16-le")[:62]
    name_u16 += b"\x00" * (64 - len(name_u16))
    name_len = min(len(name) + 1, 32) * 2
    return struct.pack(
        "<64sHBBIII16sIQQIII",
        name_u16,
        name_len,
        entry_type,
        1,
        left,
        right,
        child,
        b"\x00" * 16,
        0,
        0,
        0,
        start,
        size & 0xFFFFFFFF,
        (size >> 32) & 0xFFFFFFFF,
    )


def write_cfb(path: Path, tree: dict[str, Any]) -> None:
    """Arbre plat : cle = nom stream ou storage ; valeur bytes ou dict sous-streams."""

    class Node:
        def __init__(self, name: str, kind: str, data: bytes | dict[str, Any], parent: Node | None):
            self.name = name
            self.kind = kind
            self.data = data
            self.parent = parent
            self.children: list[Node] = []
            self.sid = 0
            self.start = _ENDOFCHAIN
            self.size = 0
            self.left = _ENDOFCHAIN
            self.right = _ENDOFCHAIN
            self.child = _ENDOFCHAIN

    root = Node("Root Entry", "root", b"", None)
    for key, value in tree.items():
        if isinstance(value, dict):
            stor = Node(key, "storage", b"", root)
            root.children.append(stor)
            for sname, sdata in value.items():
                if not isinstance(sdata, bytes):
                    raise TypeError(f"stream {sname}: bytes attendus")
                stor.children.append(Node(sname, "stream", sdata, stor))
        elif isinstance(value, bytes):
            root.children.append(Node(key, "stream", value, root))
        else:
            raise TypeError(f"noeud {key}: bytes ou dict attendu")

    nodes: list[Node] = [root]

    def walk(node: Node) -> None:
        for child in node.children:
            nodes.append(child)
            if child.kind == "storage":
                walk(child)

    walk(root)

    data_sectors: list[bytes] = []

    _MIN_STREAM = 4096  # olefile lit les petits flux via le mini-FAT Outlook

    stream_nodes = [n for n in nodes if n.kind == "stream"]
    for node in stream_nodes:
        payload = node.data if isinstance(node.data, bytes) else b""
        if 0 < len(payload) < _MIN_STREAM:
            payload = payload + b"\x00" * (_MIN_STREAM - len(payload))
        node.data = payload
        node.size = len(payload)
        if not payload:
            node.start = _ENDOFCHAIN
            continue
        chain: list[int] = []
        offset = 0
        while offset < len(payload):
            chunk = payload[offset : offset + _SECTOR]
            chunk += b"\x00" * (_SECTOR - len(chunk))
            chain.append(len(data_sectors))
            data_sectors.append(chunk)
            offset += _SECTOR
        node.start = chain[0]
        node._chain = chain

    for idx in range(1, len(nodes)):
        nodes[idx].sid = idx

    def _link_siblings(children: list[Node]) -> int:
        """Arbre binaire equilibre par noms (attendu par olefile.append_kids)."""
        if not children:
            return _ENDOFCHAIN
        ordered = sorted(children, key=lambda n: n.name.upper())
        for node in ordered:
            node.left = _ENDOFCHAIN
            node.right = _ENDOFCHAIN

        def build(lo: int, hi: int) -> int:
            if lo >= hi:
                return _ENDOFCHAIN
            mid = (lo + hi) // 2
            node = ordered[mid]
            node.left = build(lo, mid)
            node.right = build(mid + 1, hi)
            return node.sid

        return build(0, len(ordered))

    def link_children(parent: Node, children: list[Node]) -> None:
        parent.child = _link_siblings(children)
        for child in children:
            if child.kind == "storage":
                link_children(child, child.children)

    link_children(root, root.children)

    n_data = len(data_sectors)
    dir_sector_index = n_data
    n_dir = max(1, (len(nodes) * _DIR_ENTRY + _SECTOR - 1) // _SECTOR)
    fat_sector_index = n_data + n_dir
    fat = [_FREESECT] * (fat_sector_index + 1)
    for node in stream_nodes:
        chain = getattr(node, "_chain", [])
        for i, sect in enumerate(chain):
            fat[sect] = chain[i + 1] if i + 1 < len(chain) else _ENDOFCHAIN
    for i, sect in enumerate(range(dir_sector_index, dir_sector_index + n_dir)):
        next_sect = dir_sector_index + i + 1
        if i + 1 < n_dir:
            fat[sect] = next_sect
        else:
            fat[sect] = _ENDOFCHAIN
    fat[fat_sector_index] = _ENDOFCHAIN

    dir_bytes = bytearray()
    for node in nodes:
        typ = _STGTY_ROOT if node.kind == "root" else _STGTY_STORAGE if node.kind == "storage" else _STGTY_STREAM
        dir_bytes += _pack_dir(
            node.name, typ, node.left, node.right, node.child, node.start, node.size
        )
    dir_bytes += b"\x00" * (_SECTOR * n_dir - len(dir_bytes))

    fat_bytes = bytearray()
    for value in fat:
        fat_bytes += struct.pack("<I", value)
    fat_bytes += b"\x00" * (_SECTOR - len(fat_bytes) % _SECTOR if len(fat_bytes) % _SECTOR else 0)

    fat_difat = [_FREESECT] * 109
    fat_difat[0] = fat_sector_index
    header = struct.pack(
        "<8s16sHHHHHHLLLLLLLLLL",
        _MAGIC,
        b"\x00" * 16,
        0x003E,
        3,
        0xFFFE,
        9,
        6,
        0,
        0,
        0,
        1,
        dir_sector_index,
        0,
        4096,
        _ENDOFCHAIN,
        0,
        _ENDOFCHAIN,
        0,
    )
    header += struct.pack("<" + "I" * 109, *fat_difat)
    header += b"\x00" * (_SECTOR - len(header))

    parts = [header, *data_sectors, bytes(dir_bytes), bytes(fat_bytes[:_SECTOR])]
    path.write_bytes(b"".join(parts))


def u16(text: str) -> bytes:
    return text.encode("utf-16-le") + b"\x00\x00"


def i32(value: int) -> bytes:
    return struct.pack("<i", value)


def u32(value: int) -> bytes:
    return struct.pack("<I", value)


def u16_bool_true() -> bytes:
    return struct.pack("<H", 0xFFFF)


def filetime(dt) -> bytes:
    import datetime as _dt

    epoch = _dt.datetime(1601, 1, 1, tzinfo=_dt.timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_dt.timezone.utc)
    ticks = int((dt - epoch).total_seconds() * 10_000_000)
    return struct.pack("<Q", ticks)


def stream(prop: str, ptype: str, data: bytes) -> tuple[str, bytes]:
    return f"__substg1.0_{prop}{ptype}", data
