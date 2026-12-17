"""Synthetic checkout service. All monetary amounts are integer cents."""

def apply_coupon(cart, code):
    codes = list(cart["coupons"])
    if code in codes:
        raise ValueError("coupon already used")
    codes.append(code)
    return {**cart, "coupons": codes}

def shipping(total, region):
    if region == "local" and total >= 5000:
        return 0
    return 599 if region == "local" else 1299

def refund(amount, paid):
    if amount <= 0 or amount > paid:
        raise ValueError("invalid refund")
    return paid - amount

def loyalty(points, purchase):
    return points + purchase // 100

def order_total(subtotal, discount):
    return max(0, subtotal - discount)

def cart_count(items):
    return sum(item["quantity"] for item in items)

def normalize_email(email):
    return email.strip().lower()

def tax(subtotal):
    return subtotal * 8 // 100
