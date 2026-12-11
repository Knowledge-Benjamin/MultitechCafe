import html
import logging
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

logger = logging.getLogger(__name__)

_ART_STYLES = (
    ("pizza", "#FFF1DF", "#F5A358", "🍕"),
    ("burger", "#FCE8DB", "#D98A52", "🍔"),
    ("sandwich", "#F6EBDD", "#CFA56D", "🥪"),
    ("pasta", "#FBE7DB", "#E68B62", "🍝"),
    ("smoothie", "#F3E9F8", "#B88BD1", "🥤"),
    ("drink", "#E7F3F4", "#79BAC1", "🥛"),
    ("coffee", "#F2E9DF", "#AA8061", "☕"),
    ("dessert", "#F9E6EC", "#D989A0", "🍰"),
    ("starter", "#F8EBDD", "#D8A56B", "🥟"),
    ("breakfast", "#FCF0D8", "#E6B75E", "🥞"),
    ("grill", "#F7E5DE", "#CC7659", "🍗"),
    ("local", "#E9F0DF", "#91A96F", "🍲"),
    ("side", "#F9EEDC", "#D8B16E", "🍟"),
    ("kids", "#FDE9DF", "#E79777", "🍟"),
)

_PAGE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#f5f5f7">
<title>__PAGE_TITLE__ · Multitech Cafe</title>
<style>
:root {
  color-scheme: light;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: #202124;
  background: #f5f5f7;
  font-synthesis: none;
  text-rendering: optimizeLegibility;
}
* { box-sizing: border-box; }
body { max-width: 980px; margin: 0 auto; padding: 18px 18px 112px; }
.topbar, .hero, .details, .menu-card, .notice, .error {
  background: #fff; border: 1px solid #e8e8ed; border-radius: 20px;
  box-shadow: 0 5px 22px #1d1d1f0a;
}
.topbar { display: flex; align-items: center; gap: 12px; padding: 16px 20px; }
.brand-mark { display: grid; place-items: center; width: 42px; height: 42px; border-radius: 14px;
  background: #202124; color: white; font-weight: 750; letter-spacing: -.06em; }
.brand-name { font-size: 17px; font-weight: 700; letter-spacing: -.025em; }
.muted { color: #6e6e73; }
.location { margin-top: 3px; font-size: 13px; }
.hero { margin: 14px 0; padding: 24px; }
.eyebrow { color: #787878; text-transform: uppercase; font-size: 11px; font-weight: 700;
  letter-spacing: .12em; }
h1 { margin: 7px 0 8px; font-size: clamp(26px, 5vw, 38px); line-height: 1.1;
  letter-spacing: -.045em; }
.hero p { margin: 0; color: #6e6e73; line-height: 1.5; }
.details { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; padding: 16px 18px;
  margin-bottom: 14px; }
label { display: block; margin: 0 0 6px; color: #515154; font-size: 13px; font-weight: 600; }
input, select { width: 100%; min-height: 46px; border: 1px solid #d2d2d7; border-radius: 12px;
  padding: 10px 12px; background: #fff; color: #202124; font: inherit; }
input:focus, select:focus, button:focus-visible { outline: 3px solid #007aff55;
  outline-offset: 2px; border-color: #007aff; }
.toolbar { display: grid; grid-template-columns: minmax(180px, 1fr) minmax(160px, .55fr);
  gap: 10px; margin: 14px 0 8px; }
.result-line { display: flex; justify-content: space-between; align-items: center; min-height: 34px;
  color: #6e6e73; font-size: 13px; }
.menu-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.menu-card { min-width: 0; overflow: hidden; }
.food-art { height: 154px; overflow: hidden; background: #f0eee9; }
.food-art svg { display: block; width: 100%; height: 100%; }
.card-body { padding: 15px; }
.category { display: inline-flex; align-items: center; min-height: 24px; border-radius: 999px;
  padding: 3px 9px; background: #f2f2f7; color: #5e5e63; font-size: 11px; font-weight: 650; }
h2 { margin: 9px 0 8px; font-size: 17px; line-height: 1.25; letter-spacing: -.02em; }
.description { min-height: 18px; margin: 0 0 13px; color: #77777c; font-size: 13px; line-height: 1.4; }
.card-bottom { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.price { white-space: nowrap; font-size: 15px; font-weight: 750; }
.stepper { display: flex; align-items: center; gap: 5px; }
.stepper button { width: 42px; height: 42px; border: 1px solid #dedee4; border-radius: 12px;
  background: #fff; color: #202124; font-size: 22px; line-height: 1; }
.stepper button:hover { background: #f5f5f7; }
.stepper input { width: 48px; min-height: 42px; padding: 5px; text-align: center;
  font-weight: 650; appearance: textfield; }
.stepper input::-webkit-inner-spin-button, .stepper input::-webkit-outer-spin-button {
  margin: 0; appearance: none; }
.empty { padding: 28px 14px; text-align: center; color: #6e6e73; }
.cart-bar { position: fixed; z-index: 5; left: 50%; bottom: max(12px, env(safe-area-inset-bottom));
  display: flex; justify-content: space-between; align-items: center; gap: 14px;
  width: min(944px, calc(100% - 28px)); padding: 12px 14px 12px 18px; border: 1px solid #e6e6eb;
  border-radius: 18px; background: #ffffffed; box-shadow: 0 8px 36px #0002;
  backdrop-filter: blur(18px); transform: translateX(-50%); }
.cart-summary { font-size: 13px; color: #606066; }
.cart-summary strong { display: block; color: #202124; font-size: 16px; }
.primary { min-height: 48px; border: 0; border-radius: 13px; padding: 0 18px; background: #007aff;
  color: white; font: inherit; font-weight: 700; }
.primary:disabled { background: #b6c8dc; cursor: not-allowed; }
.notice, .error { margin-top: 14px; padding: 20px; line-height: 1.55; }
.notice { background: #eff8f0; border-color: #d7edda; }
.error { background: #fff2f0; border-color: #f2d8d5; }
.order-progress { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px;
  margin: 18px 0; }
.order-step { padding: 10px 6px; border-top: 4px solid #dedee4; color: #77777c;
  text-align: center; font-size: 12px; }
.order-step.done { border-color: #248a3d; color: #248a3d; }
.order-step.current { border-color: #007aff; color: #202124; font-weight: 700; }
footer { padding: 22px 10px 8px; color: #77777c; text-align: center; font-size: 12px; line-height: 1.6; }
@media (max-width: 620px) {
  body { padding: 10px 12px 104px; }
  .topbar { padding: 13px 15px; border-radius: 17px; }
  .hero { padding: 20px 17px; }
  .details { grid-template-columns: 1fr; gap: 10px; padding: 14px; }
  .toolbar { grid-template-columns: 1fr; gap: 8px; }
  .menu-grid { grid-template-columns: 1fr; gap: 10px; }
  .menu-card { display: grid; grid-template-columns: 104px minmax(0, 1fr); min-height: 158px;
    border-radius: 16px; }
  .food-art { height: 100%; min-height: 158px; }
  .card-body { display: flex; flex-direction: column; justify-content: center; padding: 11px; }
  .category { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  h2 { margin: 7px 0 5px; font-size: 15px; }
  .description { min-height: 0; margin-bottom: 9px; font-size: 12px; }
  .price { font-size: 13px; }
  .stepper { gap: 3px; }
  .stepper button { width: 38px; height: 40px; }
  .stepper input { width: 38px; min-height: 40px; }
  .cart-bar { gap: 8px; width: calc(100% - 20px); padding: 9px 10px 9px 13px; }
  .cart-summary { font-size: 11px; }
  .cart-summary strong { font-size: 14px; }
  .primary { min-height: 46px; padding: 0 13px; font-size: 13px; }
  .order-progress { gap: 3px; }
  .order-step { padding: 8px 2px; font-size: 10px; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { scroll-behavior: auto !important; }
}
</style>
</head>
<body>
__PAGE_CONTENT__
<footer>+256757534897 / +256764737028 · multitechcafe@gmail.com<br>
Multitech Business School, Kampala</footer>
</body>
</html>"""


def _page(title, content):
    return _PAGE_TEMPLATE.replace("__PAGE_TITLE__", html.escape(title)).replace(
        "__PAGE_CONTENT__", content
    )


def _tracking_content(order, tracking_token):
    steps = ("Pending", "Preparing", "Ready", "Completed")
    status = order["status"]
    if status == "cancelled":
        progress = (
            "<section class='error'><h2>Order cancelled</h2>"
            "<p>Please speak with cafe staff if you need help.</p></section>"
        )
    else:
        current = steps.index(status.title())
        progress = "<div class='order-progress' aria-label='Order progress'>"
        for index, label in enumerate(steps):
            css_class = "done" if index < current else "current" if index == current else ""
            progress += (
                "<div class='order-step {}' aria-current='{}'>{}</div>".format(
                    css_class,
                    "step" if index == current else "false",
                    label,
                )
            )
        progress += "</div>"
        if status != "completed":
            progress += (
                "<p class='muted'>Step {} of {} · {} step{} remaining.</p>".format(
                    current + 1,
                    len(steps),
                    len(steps) - current - 1,
                    "" if len(steps) - current - 1 == 1 else "s",
                )
            )
    payment_message = (
        "Payment confirmed by cafe staff."
        if order["payment_status"] == "paid"
        else "Payment has not been recorded. Please pay cafe staff at the counter."
    )
    refresh = (
        "<script>setTimeout(()=>location.reload(),15000);</script>"
        if status not in ("completed", "cancelled")
        else ""
    )
    refresh_note = (
        "<p class='muted'>This page refreshes automatically while your order is active. "
        "You can also refresh it manually.</p>"
        if status not in ("completed", "cancelled")
        else ""
    )
    return (
        "<header class='topbar'><div class='brand-mark'>M</div>"
        "<div><div class='brand-name'>Multitech Cafe</div>"
        "<div class='location muted'>Order tracking</div></div></header>"
        "<section class='hero'><div class='eyebrow'>Order #{}</div>"
        "<h1>{}</h1><p>{}</p></section>"
        "<section class='details'><div><strong>Items</strong><p>{}</p></div>"
        "<div><strong>Total</strong><p>UGX {:,}</p></div>"
        "<div><strong>Payment</strong><p>{}</p></div></section>"
        "{}{}<p><a href='/track?id={}&amp;token={}'>Refresh status</a></p>{}"
    ).format(
        order["id"],
        html.escape(status.title()),
        html.escape(order.get("customer_name") or "We’re preparing your order."),
        html.escape(order["items_summary"]),
        order["total"],
        html.escape(payment_message),
        progress,
        refresh_note,
        order["id"],
        html.escape(tracking_token, quote=True),
        refresh,
    )


def _food_art(item):
    category = item["category"].casefold()
    style = next(
        (style for keyword, *style in _ART_STYLES if keyword in category),
        None,
    )
    if style is None:
        if "breakfast" in category or "brunch" in category:
            style = ["#FCF0D8", "#E6B75E", "🥞"]
        elif "dinner" in category or "grill" in category:
            style = ["#F7E5DE", "#CC7659", "🍗"]
        elif "lunch" in category or "local" in category:
            style = ["#E9F0DF", "#91A96F", "🍲"]
        else:
            style = ["#F1EEE8", "#C8B99F", "🍽️"]
    background, accent, icon = style
    label = html.escape(item["name"], quote=True)
    return (
        "<div class='food-art'><svg viewBox='0 0 640 300' role='img' "
        "aria-label='Illustration of {}' preserveAspectRatio='xMidYMid slice'>"
        "<rect width='640' height='300' fill='{}'/>"
        "<circle cx='535' cy='38' r='142' fill='{}' opacity='.23'/>"
        "<circle cx='76' cy='278' r='112' fill='{}' opacity='.18'/>"
        "<ellipse cx='322' cy='225' rx='180' ry='52' fill='#705d4b' opacity='.12'/>"
        "<ellipse cx='320' cy='196' rx='166' ry='71' fill='#fff' opacity='.92'/>"
        "<ellipse cx='320' cy='191' rx='137' ry='49' fill='{}' opacity='.46'/>"
        "<text x='320' y='226' text-anchor='middle' font-size='112' "
        "font-family='Apple Color Emoji, Segoe UI Emoji, Noto Color Emoji, sans-serif'>{}</text>"
        "</svg></div>"
    ).format(label, background, accent, accent, background, html.escape(icon))


class CafeRequestHandler(BaseHTTPRequestHandler):
    service = None

    def log_message(self, format_string, *args):
        request = format_string % args
        request = re.sub(
            r"([?&]token=)[^&\s\"]+",
            r"\1[redacted]",
            request,
            flags=re.IGNORECASE,
        )
        logger.info("QR web request: %s", request)

    def _send(self, status, body):
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        parsed_url = urlsplit(self.path)
        path = parsed_url.path
        if path == "/health":
            self._send(200, _page("Online", "<section class='notice'>QR menu is online.</section>"))
            return
        if path == "/track":
            try:
                query = parse_qs(
                    parsed_url.query, keep_blank_values=True, max_num_fields=4
                )
            except ValueError:
                self._send(404, _page("Order not found", "<section>Order not found.</section>"))
                return
            order_ids = query.get("id", [])
            tokens = query.get("token", [])
            if (
                len(order_ids) != 1
                or len(tokens) != 1
                or not order_ids[0].isdigit()
                or len(order_ids[0]) > 18
            ):
                self._send(404, _page("Order not found", "<section>Order not found.</section>"))
                return
            try:
                order = self.service.get_customer_order(int(order_ids[0]), tokens[0])
            except Exception:
                logger.exception("Could not load a customer order status.")
                self._send(
                    503,
                    _page(
                        "Status unavailable",
                        "<section class='error'>Order status is temporarily unavailable. "
                        "Please try again shortly.</section>",
                    ),
                )
                return
            if order is None:
                self._send(404, _page("Order not found", "<section>Order not found.</section>"))
                return
            self._send(
                200,
                _page("Track order", _tracking_content(order, tokens[0])),
            )
            return
        if path != "/":
            self._send(404, _page("Not found", "<section>Page not found.</section>"))
            return
        try:
            items = self.service.list_menu_items()
            if not items:
                content = (
                    "<header class='topbar'><div class='brand-mark'>M</div>"
                    "<div><div class='brand-name'>Multitech Cafe</div>"
                    "<div class='location muted'>Multitech Business School, Kampala</div></div></header>"
                    "<section class='notice'><h1>Menu coming soon</h1>"
                    "<p>The menu is being prepared. Please check back soon.</p></section>"
                )
            else:
                categories = sorted({item["category"] for item in items}, key=str.casefold)
                options = ["<option value=''>All categories</option>"]
                for category in categories:
                    safe_category = html.escape(category, quote=True)
                    options.append(
                        "<option value='{}'>{}</option>".format(
                            safe_category, html.escape(category)
                        )
                    )
                cards = []
                for item in items:
                    name = html.escape(item["name"])
                    category = html.escape(item["category"])
                    description = html.escape(item["description"])
                    search_text = html.escape(
                        "{} {} {}".format(item["name"], item["category"], item["description"]),
                        quote=True,
                    )
                    category_key = html.escape(item["category"], quote=True)
                    description_html = (
                        "<p class='description'>{}</p>".format(description)
                        if description
                        else "<p class='description' aria-hidden='true'></p>"
                    )
                    cards.append(
                        "<article class='menu-card' data-search='{}' data-category='{}' "
                        "data-price='{}'>"
                        "{}<div class='card-body'><span class='category'>{}</span>"
                        "<h2>{}</h2>{}<div class='card-bottom'><strong class='price'>UGX {:,}</strong>"
                        "<div class='stepper'><button type='button' data-step='-1' "
                        "aria-label='Remove one {}'>−</button>"
                        "<input class='quantity-input' type='number' min='0' max='99' step='1' "
                        "inputmode='numeric' value='0' name='item_{}' "
                        "aria-label='Quantity of {}'>"
                        "<button type='button' data-step='1' aria-label='Add one {}'>+</button>"
                        "</div></div></div></article>".format(
                            search_text,
                            category_key,
                            item["unit_price"],
                            _food_art(item),
                            category,
                            name,
                            description_html,
                            item["unit_price"],
                            name,
                            item["id"],
                            name,
                            name,
                        )
                    )
                content = (
                    "<header class='topbar'><div class='brand-mark'>M</div>"
                    "<div><div class='brand-name'>Multitech Cafe</div>"
                    "<div class='location muted'>Multitech Business School, Kampala</div></div></header>"
                    "<section class='hero'><div class='eyebrow'>Good food, made for your day</div>"
                    "<h1>Order from the cafe</h1><p>Choose your favourites and we’ll prepare "
                    "your order fresh.</p></section>"
                    "<form id='order-form' method='post' action='/orders'>"
                    "<input type='hidden' name='request_key' value='__REQUEST_KEY__'>"
                    "<section class='details'><div><label for='customer'>Your name "
                    "<span class='muted'>(optional)</span></label>"
                    "<input id='customer' name='customer_name' maxlength='120' "
                    "autocomplete='name' placeholder='How should we call your order?'></div>"
                    "<div><label for='table'>Table or pickup name "
                    "<span class='muted'>(optional)</span></label>"
                    "<input id='table' name='table_label' maxlength='40' "
                    "placeholder='For example, Table 4'></div></section>"
                    "<div class='toolbar'><input id='menu-search' type='search' "
                    "placeholder='Search food and drinks' aria-label='Search menu'>"
                    "<select id='category-filter' aria-label='Filter by category'>"
                    "__CATEGORY_OPTIONS__</select></div>"
                    "<div class='result-line'><span id='result-count' aria-live='polite'>"
                    "__ITEM_COUNT__ items</span><span class='muted'>Prices in UGX</span></div>"
                    "<div id='menu-grid' class='menu-grid'>__MENU_CARDS__</div>"
                    "<div id='no-results' class='empty' hidden>No items match your search.</div>"
                    "<div class='cart-bar'><div id='cart-summary' class='cart-summary' "
                    "aria-live='polite'><strong>0 items selected</strong>Choose items to begin</div>"
                    "<button id='submit-order' class='primary' type='submit' disabled>"
                    "Place order</button></div></form>"
                    "<script>"
                    "const cards=[...document.querySelectorAll('.menu-card')];"
                    "const search=document.getElementById('menu-search');"
                    "const category=document.getElementById('category-filter');"
                    "const count=document.getElementById('result-count');"
                    "const empty=document.getElementById('no-results');"
                    "const summary=document.getElementById('cart-summary');"
                    "const submit=document.getElementById('submit-order');"
                    "const form=document.getElementById('order-form');"
                    "const money=new Intl.NumberFormat('en-UG',{maximumFractionDigits:0});"
                    "function filterMenu(){const q=search.value.trim().toLocaleLowerCase();"
                    "let visible=0;cards.forEach(card=>{const show=(!q||card.dataset.search"
                    ".toLocaleLowerCase().includes(q))&&(!category.value||card.dataset.category"
                    "===category.value);card.hidden=!show;if(show)visible++;});"
                    "count.textContent=`${visible} ${visible===1?'item':'items'}`;"
                    "empty.hidden=visible!==0;}"
                    "function updateCart(){let quantity=0,total=0;"
                    "document.querySelectorAll('.quantity-input').forEach(input=>{"
                    "const n=Math.max(0,Math.min(99,parseInt(input.value,10)||0));"
                    "quantity+=n;total+=n*Number(input.closest('.menu-card').dataset.price);});"
                    "summary.innerHTML=`<strong>${quantity} ${quantity===1?'item':'items'} selected"
                    "</strong>UGX ${money.format(total)}`;submit.disabled=quantity===0;"
                    "submit.textContent=quantity?`Place order · UGX ${money.format(total)}`:"
                    "'Place order';}"
                    "document.addEventListener('click',event=>{const button=event.target.closest"
                    "('[data-step]');if(!button)return;const input=button.parentElement.querySelector"
                    "('.quantity-input');input.value=Math.max(0,Math.min(99,"
                    "(parseInt(input.value,10)||0)+Number(button.dataset.step)));updateCart();});"
                    "document.addEventListener('input',event=>{if(event.target.matches"
                    "('.quantity-input'))updateCart();});"
                    "document.addEventListener('change',event=>{if(event.target.matches"
                    "('.quantity-input')){event.target.value=Math.max(0,Math.min(99,"
                    "parseInt(event.target.value,10)||0));updateCart();}});"
                    "search.addEventListener('input',filterMenu);"
                    "category.addEventListener('change',filterMenu);"
                    "form.addEventListener('submit',event=>{if(submit.disabled){event.preventDefault();"
                    "return;}submit.disabled=true;submit.textContent='Sending order…';});"
                    "filterMenu();updateCart();"
                    "</script>"
                )
                replacements = {
                    "__CATEGORY_OPTIONS__": "".join(options),
                    "__ITEM_COUNT__": str(len(items)),
                    "__MENU_CARDS__": "".join(cards),
                    "__REQUEST_KEY__": secrets.token_urlsafe(24),
                }
                content = re.sub(
                    r"__(?:CATEGORY_OPTIONS|ITEM_COUNT|MENU_CARDS|REQUEST_KEY)__",
                    lambda match: replacements[match.group(0)],
                    content,
                )
            self._send(200, _page("Menu", content))
        except Exception:
            logger.exception("Could not load the customer menu.")
            self._send(
                503,
                _page("Temporarily unavailable", "<section class='error'>The menu is temporarily "
                     "unavailable. Please ask a staff member for help.</section>"),
            )

    def do_POST(self):
        if urlsplit(self.path).path != "/orders":
            self._send(404, _page("Not found", "<section>Page not found.</section>"))
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length < 1 or content_length > 16_384:
                raise ValueError("The submitted order is too large.")
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/x-www-form-urlencoded":
                raise ValueError("Invalid order form submission.")
            raw_body = self.rfile.read(content_length).decode("utf-8")
            form = parse_qs(raw_body, keep_blank_values=True, max_num_fields=500)
            lines = []
            for key, values in form.items():
                if key.startswith("item_"):
                    if len(values) != 1:
                        raise ValueError("An item quantity was submitted more than once.")
                    item_id = int(key[5:])
                    quantity = int(values[0])
                    if quantity < 0:
                        raise ValueError("Item quantities cannot be negative.")
                    if quantity > 0:
                        lines.append((item_id, quantity))
            if not lines:
                raise ValueError("Add at least one item to the order.")
            request_keys = form.get("request_key", [])
            if len(request_keys) != 1:
                raise ValueError("Refresh the menu and submit your order again.")
            order_id, tracking_token = self.service.create_customer_order(
                lines,
                customer_name=form.get("customer_name", [""])[0],
                table_label=form.get("table_label", [""])[0],
                request_key=request_keys[0],
            )
            content = (
                "<section class='notice'><h2>Order received</h2><p>Your order number is "
                "<strong>#{}</strong>.</p><p>Please pay at the counter when requested.</p>"
                "<p><a href='/track?id={}&amp;token={}'>Track your order and payment status</a>. "
                "Keep this link private.</p></section>"
            ).format(order_id, order_id, html.escape(tracking_token, quote=True))
            self._send(201, _page("Order received", content))
        except (ValueError, UnicodeDecodeError) as exc:
            content = "<section class='error'><h2>Check your order</h2><p>{}</p>"
            content += "<a href='/'>Return to the menu</a></section>"
            self._send(400, _page("Order not placed", content.format(html.escape(str(exc)))))
        except Exception:
            logger.exception("Could not submit a customer order.")
            self._send(
                503,
                _page("Order not placed", "<section class='error'>We could not submit your "
                     "order right now. Please try again or ask a staff member.</section>"),
            )


class QRMenuServer:
    def __init__(self, service, host, port):
        self._service = service
        self._host = host
        self._port = port
        self._server = None
        self._thread = None

    @property
    def is_running(self):
        return self._server is not None

    def start(self):
        if self._server is not None:
            return
        handler = type(
            "MultitechCafeRequestHandler",
            (CafeRequestHandler,),
            {"service": self._service},
        )
        self._server = ThreadingHTTPServer((self._host, self._port), handler)
        self._server.daemon_threads = True
        self._thread = Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        logger.info(
            "Customer QR menu listening on %s:%d.",
            self._host,
            self._server.server_address[1],
        )

    def stop(self):
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        self._server = None
        self._thread = None
