# Coding Practice Lab

Open a Python block in Reading view and select **Practice this code**. Try predicting the output before filling the blanks.

## Easy — split a bill

#quiz #Python

```python
def split_bill(total, guests):
    return total // guests, total % guests

share, remainder = split_bill(47, 5)
print(share, remainder)
```

## Medium — count qualifying days

#quiz #Python

```python
temperatures = [18, 22, 20, 16, 24]
warm_days = 0
for temperature in temperatures:
    if temperature >= 20:
        warm_days += 1
print(warm_days)
```

## Hard — restock a shop

#quiz #Python

```python
stock = {"pens": 3, "pads": 8, "clips": 5}
target = 7
order = {item: target - count for item, count in stock.items() if count < target}
print(order)
```

## With input — price a delivery

Enter 6 as the program input for the first run. Try 3 to exercise the other branch.

#quiz #Python

```python
weight = int(input())
fee = 4
if weight > 3:
    fee += (weight - 3) * 2
print(fee)
```
