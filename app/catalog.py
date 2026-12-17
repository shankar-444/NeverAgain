from pathlib import Path
import hashlib
import subprocess
import tempfile
import shutil
import sys
import os
import time
import importlib.util
import re

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
BASE = (FIXTURES / "checkout.py").read_text(encoding="utf-8")
TESTS = tuple(re.findall(r"    def (test_\w+)\(", (FIXTURES / "test_checkout.py").read_text()))
TEST_HASH = hashlib.sha256((FIXTURES / "test_checkout.py").read_bytes()).hexdigest()
BASE_HASH = hashlib.sha256(BASE.encode()).hexdigest()
ENGINE = "pytest" if importlib.util.find_spec("pytest") else "unittest"

def candidate(id, title, desc, old, new, kind, broken=None):
    assert BASE.count(old) == 1, id
    return dict(id=id, title=title, description=desc, old=old, new=new, kind=kind, broken=broken)

CASES = {x["id"]: x for x in [
    candidate("coupon-return", "Checkout coupon refactor", "A new session simplifies voucher handling.", '    if code in codes:\n        raise ValueError("coupon already used")\n', "", "known", "test_duplicate_coupon"),
    candidate("coupon-append", "Coupon list optimization", "A cart update moves the duplicate check.", '    if code in codes:', '    if False and code in codes:', "known", "test_duplicate_coupon"),
    candidate("shipping-boundary", "Free shipping threshold", "A small threshold adjustment in fulfilment.", 'total >= 5000', 'total > 5000', "known", "test_shipping_boundary"),
    candidate("refund-cap", "Refund processing cleanup", "A proposed simplification of refund validation.", 'amount <= 0 or amount > paid', 'amount <= 0', "known", "test_over_refund"),
    candidate("coupon-safe", "Coupon copy refactor", "A readability change to cart coupon storage.", 'codes = list(cart["coupons"])', 'codes = cart["coupons"].copy()', "safe"),
    candidate("shipping-safe", "Shipping threshold clarity", "A named expression replaces a literal comparison.", '    if region == "local" and total >= 5000:', '    minimum = 5000\n    if region == "local" and total >= minimum:', "safe"),
    candidate("refund-safe", "Refund guard formatting", "Equivalent validation with reordered conditions.", 'amount <= 0 or amount > paid', 'amount > paid or amount <= 0', "safe"),
    candidate("email-novel", "Email normalization cleanup", "A proposed account contact change.", 'email.strip().lower()', 'email.strip()', "novel", "test_email_normalization"),
    candidate("tax-novel", "Tax percentage cleanup", "A rounding change in checkout tax.", 'subtotal * 8 // 100', 'round(subtotal * 8 / 100)', "novel", "test_tax_rounding"),
    candidate("loyalty-first", "Rewards rounding change", "A new points rounding strategy.", 'points + purchase // 100', 'points + round(purchase / 100)', "learning", "test_loyalty_rounding"),
    candidate("loyalty-heldout", "Rewards calculation rewrite", "A second, distinct points calculation change.", 'points + purchase // 100', 'points + (purchase + 50) // 100', "learning", "test_loyalty_rounding"),
    candidate("cart-safe", "Cart count generator refactor", "An equivalent cart count implementation.", 'sum(item["quantity"] for item in items)', 'sum([item["quantity"] for item in items])', "safe"),
]}
INCIDENTS = [
    dict(id="BUG-001", title="Duplicate coupon accepted", symptom="Applying a voucher already present in the cart grants another discount.", cause="The membership guard in apply_coupon was removed.", failed_attempt="Deduplicating after charging does not prevent the duplicate application.", fix="Reject codes already present before appending.", exception="Different coupon codes may still be added.", test="test_duplicate_coupon", aliases=["apply_coupon", "coupons", "voucher", "membership", "duplicate"], case="coupon-return"),
    dict(id="BUG-002", title="Free shipping boundary missed", symptom="A local order of exactly 5000 cents is charged shipping.", cause="The shipping comparison accidentally excludes the inclusive boundary.", failed_attempt="Changing the fee does not fix the eligibility condition.", fix="Use total >= 5000 for local free shipping.", exception="International delivery is never eligible for this rule.", test="test_shipping_boundary", aliases=["shipping", "total", "threshold", "5000", "fulfilment"], case="shipping-boundary"),
    dict(id="BUG-003", title="Refund exceeds original payment", symptom="A refund larger than paid amount creates a negative balance.", cause="The upper bound in refund validation was removed.", failed_attempt="Clamping a negative result hides the invalid refund.", fix="Reject amount > paid and nonpositive refunds.", exception="Partial refunds within the payment are valid.", test="test_over_refund", aliases=["refund", "paid", "amount", "payment", "upper bound"], case="refund-cap"),
    dict(id="BUG-004", title="Rewards points round up", symptom="A purchase of 199 cents incorrectly earns two points.", cause="loyalty uses rounding instead of integer division.", failed_attempt="Rounding the final balance preserves the over-credit.", fix="Use purchase // 100 to award whole completed units.", exception="Previously earned points are preserved.", test="test_loyalty_rounding", aliases=["loyalty", "purchase", "points", "rewards", "rounding"], case="loyalty-first"),
]
for i in INCIDENTS:
    i.update(repo_id="checkout-lab", file="checkout.py", test_version=TEST_HASH, base_hash=BASE_HASH,
             node=f"test_checkout.py::CheckoutTests::{i['test']}")

def code_for(case_id, fixed=False):
    case = CASES[case_id]
    return BASE if fixed else BASE.replace(case["old"], case["new"], 1)

def diff_for(case_id, fixed=False):
    with tempfile.TemporaryDirectory(prefix="neveragain-diff-") as d:
        root = Path(d)
        (root/"base").mkdir(); (root/"candidate").mkdir()
        (root/"base"/"checkout.py").write_text(BASE, encoding="utf-8")
        (root/"candidate"/"checkout.py").write_text(code_for(case_id, fixed), encoding="utf-8")
        p = subprocess.run(["git","--no-pager","diff","--no-index","--no-ext-diff","--","base/checkout.py","candidate/checkout.py"], cwd=root, text=True, capture_output=True, timeout=5)
        if p.returncode not in (0,1): raise RuntimeError("Git diff failed")
        return p.stdout.replace("a/base/checkout.py","a/checkout.py").replace("b/candidate/checkout.py","b/checkout.py")

def run_tests(case_id, ids, fixed=False):
    """Execute only checked-in fixtures and allowlisted methods; never model commands."""
    if case_id not in CASES or any(t not in TESTS for t in ids): raise ValueError("Untrusted case or test")
    start = time.perf_counter()
    results = []
    with tempfile.TemporaryDirectory(prefix="neveragain-test-") as d:
        root = Path(d)
        (root/"checkout.py").write_text(code_for(case_id, fixed), encoding="utf-8")
        shutil.copyfile(FIXTURES/"test_checkout.py", root/"test_checkout.py")
        env = {k:v for k,v in os.environ.items() if k.upper() in {"PATH","SYSTEMROOT","WINDIR","TEMP","TMP","HOME","USERPROFILE","LANG","LC_ALL"}}
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONIOENCODING="utf-8")
        selected = list(dict.fromkeys(ids))
        if selected:
            nodes = [f"test_checkout.py::CheckoutTests::{t}" for t in selected]
            cmd = [sys.executable,"-m","pytest","-v","--tb=short","-p","no:cacheprovider",*nodes] if ENGINE=="pytest" else [sys.executable,"-m","unittest","-v",*[f"test_checkout.CheckoutTests.{t}" for t in selected]]
            t0 = time.perf_counter()
            try:
                p = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, errors="replace", timeout=12)
                output = (p.stdout+p.stderr).replace(str(root),"<fixture>")
                for test,node in zip(selected,nodes):
                    if ENGINE=="pytest":
                        match = re.search(re.escape(node)+r"\s+(PASSED|FAILED|ERROR|SKIPPED)",output)
                        status = {"PASSED":"pass","FAILED":"fail"}.get(match.group(1),"error") if match else "error"
                    else:
                        match = re.search(re.escape(test)+r" \(test_checkout\.CheckoutTests\."+re.escape(test)+r"\) \.\.\. (ok|FAIL|ERROR|skipped)",output)
                        status = {"ok":"pass","FAIL":"fail"}.get(match.group(1),"error") if match else "error"
                    if p.returncode not in (0,1): status="error"
                    results.append(dict(test=test,node=node,status=status,output=output[-9000:],ms=None))
            except subprocess.TimeoutExpired:
                results=[dict(test=t,node=n,status="error",output="Suite exceeded 12-second timeout.",ms=None) for t,n in zip(selected,nodes)]
    return dict(tests=results, ms=round((time.perf_counter()-start)*1000,1), engine=ENGINE)

def ids_for(records):
    return list(dict.fromkeys(r["test"] for r in records if r.get("test_version")==TEST_HASH and r.get("test") in TESTS))
