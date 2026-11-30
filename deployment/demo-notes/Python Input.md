---
tags: [quiz, Python]
---
# Python Input

## Read two measurements

**Term:** Standard input
**Definition:** The stream a program reads from when it calls Python's `input()` function.

Type conversion:: Creating a value of one type from a value of another type.

Open **Practice this code**. Enter `12` and `7` on separate lines for the outside and inside concentrations, both in mmol/L. Predict which way the solute would diffuse if it could cross the membrane. Then try equal values.

```python
outside = int(input())
inside = int(input())
if outside > inside:
    print("inward")
elif outside < inside:
    print("outward")
else:
    print("no net movement")
```

## Follow the running total

Accumulator

A variable that stores a running result as a [loop](Python%20Basics.md) processes each value.

Each reading below counts cells in a different field of view. Predict the three lines of output.

```py
total = 0
for count in [3, 5, 2]:
    total += count
    print(total)
```

The [[Python Basics|Python glossary]] names the control structures. The [membrane transport note](Membranes.md) explains the direction printed by the first program.
