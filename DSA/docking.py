# SPDX-License-Identifier: MIT
"""Power-off dock enumeration. The base owns the slot; the removable cover owns the ROM."""

from dataclasses import dataclass
from pathlib import Path

SLOTS = (3, 5, 9, 13)


def crc8(data):
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ (0x8C if value & 1 else 0)
    return value


def rom(serial):
    prefix = b'\x2d' + serial.to_bytes(6, 'little')
    return prefix + bytes([crc8(prefix)])


@dataclass(frozen=True)
class Calibration:
    serial: int
    gain: float
    zero_counts: float
    wind_zero: tuple

    @property
    def uid(self):
        return rom(self.serial)


# Bench fixtures only; these are not calibration certificates. The register
# is indexed by immutable ROM, never by station number or discovery order.
PROBES = (
    Calibration(101, 1.01, 16.0, (0.001, -0.002)),
    Calibration(102, 0.99, -9.0, (-0.002, 0.001)),
    Calibration(103, 1.00, 7.0, (0.001, 0.002)),
)
REGISTRY = {p.uid: p for p in PROBES}


def fixture(movable_slot):
    if movable_slot not in (3, 5):
        raise ValueError('A2 movable socket must be B03 or B05')
    # Deliberately enumerate in a different order from the spatial channel order.
    return [(13, PROBES[2].uid), (movable_slot, PROBES[0].uid), (9, PROBES[1].uid)]


def validate_sites(sites):
    if len(sites) != 4 or sites[0] != 'H00':
        raise ValueError('Expected H00 and three auxiliary observations')
    labels = [f'B{n:02}' for n in SLOTS]
    if any(s not in labels for s in sites[1:]) or list(sites[1:]) != sorted(set(sites[1:])):
        raise ValueError('Unsupported, duplicate or unordered sampling stations')


def enumerate_nodes(nodes):
    located = []
    for node in nodes:
        kind, seq, record = node.receive(1.0)
        if (kind, seq, len(record)) != (0x81, 0, 10) or record[0] != 1:
            raise ValueError('Unsupported dock announcement')
        slot, uid = record[1], record[2:]
        if slot not in SLOTS or crc8(uid) != 0 or uid not in REGISTRY:
            raise ValueError('Invalid socket, ROM CRC or unknown calibration')
        located.append((slot, REGISTRY[uid], node))
    located.sort(key=lambda row: row[0])
    validate_sites(['H00', *[f'B{s:02}' for s, _, _ in located]])
    if len({c.uid for _, c, _ in located}) != len(located):
        raise ValueError('Duplicate payload identity')
    return located


class ModuleChannels:
    """Transform station-ordered samples using fixed, module-ordered SIL instruments."""

    def __init__(self, records):
        import numpy as np

        self.order = np.array([0, *[1 + PROBES.index(c) for c in records]])
        self.physical = np.argsort(self.order)
        self.gain = np.array([c.gain for c in records])
        self.zero = np.array([c.zero_counts for c in records])
        self.wind_zero = np.array([c.wind_zero for c in records])
        # Model the transducers independently of the imperfect registry values.
        idx = self.order[1:] - 1
        self.factory_gain = np.array([1.011, 0.988, 1.002])[idx]
        self.factory_zero = np.array([18.0, -11.0, 8.0])[idx]
        self.factory_wind = np.array([[0.0013, -0.0021], [-0.0017, 0.0014], [0.0008, 0.0023]])[idx]

    def encode(self, raw, device):
        import numpy as np

        counts = raw[..., self.order].copy()
        signal = counts[..., 1:] - device.offset[self.order[1:]]
        counts[..., 1:] = np.rint(signal / self.factory_gain + self.factory_zero)
        return counts

    def calibrate(self, counts, device):
        ppm = counts.astype(float)
        ppm[..., 0] -= device.zero[0]
        ppm[..., 1:] = (counts[..., 1:] - self.zero) * self.gain
        return ppm

    def wind(self, air, error):
        vector = air + error[..., self.order, :]
        vector[..., 1:, :] += self.factory_wind - self.wind_zero
        return vector


def start_node(slot, uid):
    from wire import Controller

    class Dock(Controller):
        sil_image = Path(__file__).resolve().parent / 'firmware/S1_DOCK_sil.elf'

    if len(uid) != 8 or not 0 <= slot <= 255:
        raise ValueError('Invalid SIL fixture')
    return Dock(
        sil_devices=(
            '-device',
            f'loader,addr=0x20010000,data={slot},data-len=1',
            '-device',
            f'loader,addr=0x20010100,data=0x{int.from_bytes(uid, "little"):016x},data-len=8',
        )
    )
