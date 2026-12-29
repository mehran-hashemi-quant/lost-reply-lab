![No reply. Send it again? Fault injection for order execution](cover.jpg)

# Lost reply lab

[![tests](https://github.com/mehran-hashemi-quant/lost-reply-lab/actions/workflows/tests.yml/badge.svg)](https://github.com/mehran-hashemi-quant/lost-reply-lab/actions/workflows/tests.yml)

**You send an order and the broker does not answer. Did it execute? Send it again and you may own twice as much.
This lab breaks a fake broker on purpose and counts the damage of three ways to react.**

![Orders executed too much, of 20,000: send again 2,346, look once 935, journal and wait 0](images/damage.png)

| 20,000 orders, 20% of requests fail, crashes at random | Executed too much | Executed too little | Client's book is wrong | Seconds per order |
|---|---:|---:|---:|---:|
| No answer? Send again | 2,346 | 699 | 2,366 | 1.1 |
| No answer? Look at the order list once, then send again | 935 | 1,426 | 916 | 1.0 |
| **Write a journal, then wait until the answer is certain** | **0** | **1** | **0** | 3.9 |

The one short order was still not completely filled after six tries. The client stopped on purpose and its book was right.
Safety has a price too: the safe client is slower.

```bash
pip install -e .
python -m lostreply          # prints the table above, about 5 seconds
```

## The idea

No answer does not mean "failed". It means **unknown**, and unknown is a state of its own.

```mermaid
stateDiagram-v2
    [*] --> Intent: write to journal
    Intent --> Sent: write to journal, then send
    Sent --> Known: answer arrives
    Sent --> Unknown: silence or crash
    Unknown --> Unknown: ask the order list again
    Unknown --> Known: full fill found, or settle time is over
    Known --> Sent: volume still missing
    Known --> Done: complete, or six tries used
    Done --> [*]
```

1. Every step is on disk **before** it happens, so a restart continues where the crash was.
2. Every send carries its own tag, so its fills can be found later.
3. After silence, nothing is sent until the fill is found or the settle time has passed.
4. Only the missing volume is sent again.

## What can go wrong here

| Fault | What the client sees | What really happened |
|---|---|---|
| Lost reply | silence | executed |
| Lost request | silence | nothing |
| Late execution | silence, and the order list is empty | executed up to 20 s later |
| Partial fill | half the volume | half the volume |
| Partial fill, reply lost | silence | half the volume |
| Refused | a refusal | nothing |
| Crash | the program dies between any two steps | any of the above |

Late execution is the hard one: looking once at the order list is not enough, because the list is still empty.

## How it is tested

- **Every** sequence of three faults (343), each with no crash, one crash and two crashes at all early steps:
  12,691 cases, and the executed volume must be exact in all of them.
- A random storm: 60% faults, 5% crash chance at each step.
- A real journal file: a half-written last line is cut off, and damage in the middle stops the program.
- The opposite test: with a wait that is too short, the double order **must** appear, and the audit must report it.

One of these tests found a real bug before publication: a finished order number could be reused with another volume
and the client answered "done". It now refuses.

## Limits

- **The guarantee depends on one assumption:** nothing executes later than the settle time. The right chart shows what
  happens when that is wrong. No client can remove this risk if the broker accepts duplicates. It can only wait longer,
  and check afterwards with `audit()`.
- One client and one order at a time. Prices are not simulated.
- If a broker offers real idempotency keys, use them first.

## Where it comes from

I met this problem in my own trading software. In a seven-year simulated run with hidden replies it recovered
1,287 of 1,287 lost answers without a duplicate: see
[note 11](https://github.com/mehran-hashemi-quant/gold-research-notes/blob/main/notes/11-lost-replies.md).
This repository is a separate clean version. None of that software's code is in it.

Mehran Hashemi. MIT licence. Not financial advice.
