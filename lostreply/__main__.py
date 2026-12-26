import argparse

from .clients import SafeClient
from .experiment import CLIENTS, run

p = argparse.ArgumentParser(prog="lostreply", description="Count the damage after broken broker replies.")
p.add_argument("--orders", type=int, default=20000)
p.add_argument("--fault-rate", type=float, default=0.2)
p.add_argument("--seed", type=int, default=0)
a = p.parse_args()

print(f"{a.orders:,} orders, {a.fault_rate:.0%} of requests fail in one of six ways, 1% crash chance per step\n")
print(f"{'client':<28}{'too much':>10}{'too little':>12}{'wrong book':>12}{'sec/order':>11}")
for name, kind in CLIENTS.items():
    d = run(kind, a.orders, a.fault_rate, seed=a.seed)
    print(f"{name:<28}{d.too_much:>10,}{d.too_little:>12,}{d.wrong_book:>12,}{d.seconds:>11.1f}")

print("\nThe wait decides. Orders can execute up to 20 s after the 5 s timeout, plus 1 s until they are listed:")
for settle in (5, 10, 15, 20, 26, 30):
    d = run(SafeClient, a.orders, a.fault_rate, seed=a.seed, settle=settle)
    print(f"  wait {settle:>2} s after sending -> {d.too_much:>4,} orders executed too much")
