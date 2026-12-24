# The README demo

`docs/demo.gif` is drawn from the real output of these commands, run on the demo repo. Nothing in it is typed by hand.

```bash
python scripts/make_demo_repo.py /tmp/shop && cd /tmp/shop
mkdir -p ~/repro && cat > ~/repro/test_repro.py <<'PY'
from shop.pricing import order_total


def test_order_without_discount():
    assert order_total([(10.0, 2)]) == 20.0
PY
O=/tmp/demo-out && mkdir -p $O
cp prod-error.txt $O/1.txt
redhanded suspects --trace prod-error.txt --good v1.4.0 > $O/2.txt
redhanded bisect --good v1.4.0 --test "python -m pytest -q ~/repro/test_repro.py" > $O/3.txt
sed -i 's/    rate = 1 - discount  # simplified: one code path for every order/    rate = 1 - (discount or 0)/' shop/pricing.py
cp ~/repro/test_repro.py tests/test_no_discount.py
git diff shop/pricing.py | tail -4 > $O/4.txt
redhanded verify --repro-test tests/test_no_discount.py \
  --repro "python -m pytest -q tests/test_no_discount.py" \
  --suite "python -m pytest -q tests --junitxml={junit}" > $O/5.txt
redhanded report > $O/6.txt
python scripts/render_demo_gif.py $O docs/demo.gif
```

On macOS, use `sed -i ''` in place of `sed -i`.
