import ipaddress
import logging
import socket
import threading
import time
import tkinter as tk
from decimal import Decimal, InvalidOperation
from tkinter import messagebox, simpledialog, ttk

try:
    import qrcode
    from PIL import ImageTk
except ImportError as exc:
    raise RuntimeError(
        "QR code support is missing. Install the project requirements with "
        "'python -m pip install -r requirements.txt'."
    ) from exc

from .service import PAYMENT_METHODS, ROLES
from .web import QRMenuServer

logger = logging.getLogger(__name__)

COLORS = {
    "background": "#F5F5F7",
    "surface": "#FFFFFF",
    "text": "#1D1D1F",
    "muted": "#6E6E73",
    "accent": "#007AFF",
    "border": "#E5E5EA",
    "success": "#248A3D",
}
FONT = "Segoe UI"


def _filter_menu_items(items, query="", category="All categories", availability="All items"):
    needle = query.strip().casefold()
    filtered = []
    for item in items:
        if category != "All categories" and item["category"] != category:
            continue
        if availability == "Active" and not item["is_active"]:
            continue
        if availability == "Inactive" and item["is_active"]:
            continue
        searchable = " ".join(
            (item["name"], item["category"], item["description"])
        ).casefold()
        if needle and needle not in searchable:
            continue
        filtered.append(item)
    return filtered


def _filter_orders(orders, query="", status="All statuses", source="All sources"):
    needle = query.strip().casefold()
    filtered = []
    for order in orders:
        if status != "All statuses" and order["status"].title() != status:
            continue
        if source != "All sources" and order["source"].upper() != source:
            continue
        searchable = " ".join(
            str(order.get(field, ""))
            for field in ("id", "source", "customer_name", "table_label", "items_summary",
                          "status", "payment_status")
        ).casefold()
        if needle and needle not in searchable:
            continue
        filtered.append(order)
    return filtered


def _tree_sort_key(value):
    text = str(value).strip()
    try:
        return 0, Decimal(text.replace(",", ""))
    except InvalidOperation:
        return 1, text.casefold()


def _count_label(count, noun):
    return "{} {}{}".format(count, noun, "" if count == 1 else "s")


def _order_progress(status, role):
    steps = ("Pending", "Preparing", "Ready", "Completed")
    if status == "Cancelled":
        return "Cancelled · No further steps", 0, "Order closed", False
    if status not in steps:
        return "Order status unavailable", 0, "Advance status", False
    index = steps.index(status)
    if status == "Completed":
        return "Step 4 of 4 · Completed", 4, "Order completed", False
    next_status = steps[index + 1]
    if next_status == "Completed" and role == "kitchen":
        return (
            "Step 3 of 4 · Ready — next: Completion (cashier/admin)",
            3,
            "Waiting for cashier/admin",
            False,
        )
    return (
        "Step {} of 4 · {} — next: {}".format(index + 1, status, next_status),
        index + 1,
        "Move to {}".format(next_status),
        role in ("admin", "cashier", "kitchen"),
    )


def _can_cancel_order(status, payment_status, role):
    return (
        role in ("admin", "cashier")
        and status not in ("Completed", "Cancelled")
        and payment_status != "Paid"
    )


def _local_address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("1.1.1.1", 53))
            address = probe.getsockname()[0]
        ip = ipaddress.ip_address(address)
        if ip.is_private and not ip.is_loopback and not ip.is_link_local:
            logger.info("Selected QR menu address from active network route: %s", address)
            return address
    except OSError:
        logger.debug("Could not determine the active network route for the QR menu.")

    try:
        addresses = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        for result in addresses:
            address = ipaddress.ip_address(result[4][0])
            if address.is_private and not address.is_loopback and not address.is_link_local:
                logger.warning(
                    "Using fallback QR menu address %s; verify it is reachable from customer devices.",
                    address,
                )
                return str(address)
    except OSError:
        logger.exception("Could not detect a local network address.")
    return "127.0.0.1"


class CafeApp:
    def __init__(self, root, service, settings):
        self.root = root
        self.service = service
        self.settings = settings
        self.user = None
        self._cart = {}
        self._busy_operations = 0
        self._menu_items = []
        self._pos_menu_items = []
        self._orders = []
        self._status_var = tk.StringVar(value="Ready")
        self._web_server = QRMenuServer(service, settings.web_host, settings.web_port)
        self._configure_window()
        self._show_login()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        threading.Thread(target=self._start_web_server, daemon=True).start()

    def _configure_window(self):
        self.root.title("Multitech Cafe | Point of Sale")
        self.root.geometry("1120x760")
        self.root.minsize(900, 620)
        self.root.configure(bg=COLORS["background"])
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10))
        style.configure("TFrame", background=COLORS["background"])
        style.configure("Card.TFrame", background=COLORS["surface"])
        style.configure("TLabel", background=COLORS["background"], foreground=COLORS["text"])
        style.configure("Muted.TLabel", foreground=COLORS["muted"])
        style.configure("Title.TLabel", font=(FONT, 21, "bold"))
        style.configure("Heading.TLabel", font=(FONT, 13, "bold"))
        style.configure(
            "TButton", padding=(12, 8), background=COLORS["accent"], foreground="white"
        )
        style.map("TButton", background=[("disabled", "#A9CFFF"), ("active", "#0066D6")])
        style.configure("TEntry", padding=8)
        style.configure("TNotebook", background=COLORS["background"], borderwidth=0)
        style.configure("TNotebook.Tab", padding=(18, 10))
        style.configure(
            "Treeview",
            rowheight=32,
            background=COLORS["surface"],
            fieldbackground=COLORS["surface"],
            borderwidth=0,
        )
        style.configure("Treeview.Heading", font=(FONT, 10, "bold"), padding=8)

    def _show_login(self):
        self.login_frame = ttk.Frame(self.root, padding=36)
        self.login_frame.place(relx=0.5, rely=0.47, anchor="center", width=420)
        ttk.Label(self.login_frame, text="Multitech Cafe", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            self.login_frame,
            text="Multitech Business School, Kampala",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(3, 24))
        ttk.Label(self.login_frame, text="Staff sign in", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(self.login_frame, text="Username").pack(anchor="w", pady=(18, 4))
        self.username_entry = ttk.Entry(self.login_frame)
        self.username_entry.pack(fill="x")
        ttk.Label(self.login_frame, text="Password").pack(anchor="w", pady=(14, 4))
        self.password_entry = ttk.Entry(self.login_frame, show="•")
        self.password_entry.pack(fill="x")
        self.password_entry.bind("<Return>", lambda _event: self._login())
        self.login_button = ttk.Button(self.login_frame, text="Sign in", command=self._login)
        self.login_button.pack(fill="x", pady=(18, 10))
        self.login_status_var = tk.StringVar(value="Ready")
        ttk.Label(self.login_frame, textvariable=self.login_status_var, style="Muted.TLabel").pack(
            anchor="w", pady=(0, 4)
        )
        ttk.Label(
            self.login_frame,
            text="First run? Create the first admin with:\npython -m multitech_cafe create-admin",
            style="Muted.TLabel",
            justify="left",
        ).pack(anchor="w", pady=(8, 0))
        self.username_entry.focus_set()

    def _login(self):
        username = self.username_entry.get()
        password = self.password_entry.get()
        if not username or not password:
            messagebox.showwarning("Sign in", "Enter your username and password.", parent=self.root)
            return
        def finish(user):
            if user is None:
                self.password_entry.delete(0, "end")
                messagebox.showerror("Sign in failed", "Check your username and password.")
                return
            self.user = user
            self.login_frame.destroy()
            self._show_workspace()

        self._run_async(
            lambda: self.service.authenticate(username, password),
            finish,
            "Checking account…",
            busy_controls=(self.login_button,),
            busy_text="Signing in…",
        )

    def _show_workspace(self):
        header = ttk.Frame(self.root, padding=(22, 16))
        header.pack(fill="x")
        ttk.Label(header, text="Multitech Cafe", style="Title.TLabel").pack(side="left")
        ttk.Label(
            header,
            text="  ·  Multitech Business School, Kampala",
            style="Muted.TLabel",
        ).pack(side="left", pady=(6, 0))
        ttk.Label(header, text=self.user["username"] + " · " + self.user["role"].title()).pack(
            side="right", pady=(5, 0)
        )
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        self.order_tree = None
        self.pos_menu_tree = None
        self.cart_tree = None
        self.menu_tree = None
        self.user_tree = None
        if self.user["role"] in ("admin", "cashier"):
            self._build_pos_tab()
        self._build_orders_tab()
        if self.user["role"] == "admin":
            self._build_menu_tab()
            self._build_users_tab()
            self._build_qr_tab()
            self._refresh_menu()
        status = ttk.Frame(self.root, padding=(20, 6))
        status.pack(fill="x")
        ttk.Label(status, textvariable=self._status_var, style="Muted.TLabel").pack(side="left")
        self.progressbar = ttk.Progressbar(status, mode="indeterminate", length=120)
        if self._busy_operations:
            self.progressbar.pack(side="right", padx=(12, 0))
            self.progressbar.start(12)
        ttk.Label(
            status,
            text="+256757534897 / +256764737028  ·  multitechcafe@gmail.com",
            style="Muted.TLabel",
        ).pack(side="right")
        self._refresh_orders()
        if self.pos_menu_tree is not None:
            self._refresh_pos_menu()

    def _build_pos_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Point of Sale")
        tab.columnconfigure(0, weight=3)
        tab.columnconfigure(1, weight=2)
        tab.rowconfigure(1, weight=1)
        ttk.Label(tab, text="Create an order", style="Heading.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )

        menu_panel = ttk.Frame(tab, style="Card.TFrame", padding=12)
        menu_panel.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        cart_panel = ttk.Frame(tab, style="Card.TFrame", padding=12)
        cart_panel.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        ttk.Label(menu_panel, text="Menu", style="Heading.TLabel").pack(anchor="w", pady=(0, 8))
        menu_filters = ttk.Frame(menu_panel, style="Card.TFrame")
        menu_filters.pack(fill="x", pady=(0, 8))
        self.pos_menu_search_var = tk.StringVar()
        self.pos_menu_category_var = tk.StringVar(value="All categories")
        self.pos_menu_count_var = tk.StringVar(value="0 items")
        ttk.Label(menu_filters, text="Search").pack(side="left", padx=(0, 6))
        ttk.Entry(menu_filters, textvariable=self.pos_menu_search_var).pack(
            side="left", fill="x", expand=True
        )
        self.pos_menu_search_var.trace_add("write", lambda *_args: self._apply_pos_menu_filters())
        self.pos_menu_category = ttk.Combobox(
            menu_filters,
            textvariable=self.pos_menu_category_var,
            values=("All categories",),
            state="readonly",
            width=22,
        )
        self.pos_menu_category.pack(side="left", padx=(8, 0))
        ttk.Label(menu_filters, textvariable=self.pos_menu_count_var, style="Muted.TLabel").pack(
            side="left", padx=(8, 0)
        )
        self.pos_menu_category.bind(
            "<<ComboboxSelected>>", lambda _event: self._apply_pos_menu_filters()
        )
        self.pos_menu_tree = self._tree(
            menu_panel,
            ("id", "name", "category", "price"),
            ("ID", "Item", "Category", "Price (UGX)"),
            (50, 180, 110, 110),
        )
        self.pos_menu_tree._wrapper.pack(fill="both", expand=True)
        add_controls = ttk.Frame(menu_panel, style="Card.TFrame")
        add_controls.pack(fill="x", pady=(10, 0))
        ttk.Label(add_controls, text="Quantity").pack(side="left")
        self.quantity_var = tk.StringVar(value="1")
        ttk.Spinbox(add_controls, from_=1, to=99, width=5, textvariable=self.quantity_var).pack(
            side="left", padx=8
        )
        ttk.Button(add_controls, text="Add to order", command=self._add_to_cart).pack(side="right")

        ttk.Label(cart_panel, text="Current order", style="Heading.TLabel").pack(
            anchor="w", pady=(0, 8)
        )
        self.cart_tree = self._tree(
            cart_panel, ("id", "name", "quantity", "price"),
            ("ID", "Item", "Qty", "Unit price"), (45, 160, 50, 90)
        )
        self.cart_tree["displaycolumns"] = ("name", "quantity", "price")
        self.cart_tree._wrapper.pack(fill="both", expand=True)
        ttk.Button(cart_panel, text="Remove selected", command=self._remove_from_cart).pack(
            anchor="e", pady=(8, 12)
        )
        self.customer_name_var = tk.StringVar()
        self.table_label_var = tk.StringVar()
        ttk.Label(cart_panel, text="Customer name").pack(anchor="w")
        ttk.Entry(cart_panel, textvariable=self.customer_name_var).pack(fill="x", pady=(3, 8))
        ttk.Label(cart_panel, text="Table or pickup name").pack(anchor="w")
        ttk.Entry(cart_panel, textvariable=self.table_label_var).pack(fill="x", pady=(3, 10))
        self.cart_total_var = tk.StringVar(value="Total: UGX 0")
        ttk.Label(cart_panel, textvariable=self.cart_total_var, style="Heading.TLabel").pack(
            anchor="e", pady=(4, 8)
        )
        self.place_order_button = ttk.Button(
            cart_panel, text="Place POS order", command=self._submit_pos_order
        )
        self.place_order_button.pack(fill="x")

    def _build_orders_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Orders & Kitchen")
        ttk.Label(tab, text="Order fulfilment", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            tab,
            text="Follow each order through the kitchen and hand it off when complete.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(3, 12))
        filters = ttk.Frame(tab)
        filters.pack(fill="x", pady=(0, 10))
        ttk.Label(filters, text="Search").pack(side="left", padx=(0, 6))
        self.order_search_var = tk.StringVar()
        ttk.Entry(filters, textvariable=self.order_search_var, width=30).pack(side="left")
        self.order_count_var = tk.StringVar(value="0 orders")
        ttk.Label(filters, textvariable=self.order_count_var, style="Muted.TLabel").pack(
            side="right"
        )
        self.order_status_var = tk.StringVar(value="All statuses")
        ttk.Combobox(
            filters,
            textvariable=self.order_status_var,
            values=("All statuses", "Pending", "Preparing", "Ready", "Completed", "Cancelled"),
            state="readonly",
            width=16,
        ).pack(side="left", padx=(8, 0))
        self.order_source_var = tk.StringVar(value="All sources")
        ttk.Combobox(
            filters,
            textvariable=self.order_source_var,
            values=("All sources", "POS", "QR"),
            state="readonly",
            width=13,
        ).pack(side="left", padx=(8, 0))
        self.order_search_var.trace_add("write", lambda *_args: self._apply_order_filters())
        self.order_status_var.trace_add("write", lambda *_args: self._apply_order_filters())
        self.order_source_var.trace_add("write", lambda *_args: self._apply_order_filters())
        self.order_tree = self._tree(
            tab,
            ("id", "created", "source", "customer", "items", "status", "payment", "total"),
            ("Order", "Time", "Source", "Customer / table", "Items", "Status", "Payment", "Total UGX"),
            (65, 130, 70, 145, 250, 100, 90, 110),
        )
        self.order_tree._wrapper.pack(fill="both", expand=True)
        self.order_tree.bind("<<TreeviewSelect>>", lambda _event: self._update_order_progress())
        self.order_progress_var = tk.StringVar(value="Select an order to see its next step.")
        ttk.Label(tab, textvariable=self.order_progress_var, style="Heading.TLabel").pack(
            anchor="w", pady=(12, 4)
        )
        self.order_progressbar = ttk.Progressbar(
            tab, mode="determinate", maximum=4, value=0
        )
        self.order_progressbar.pack(fill="x")
        controls = ttk.Frame(tab)
        controls.pack(fill="x", pady=(12, 0))
        self.refresh_orders_button = ttk.Button(
            controls, text="Refresh", command=self._refresh_orders
        )
        self.refresh_orders_button.pack(side="left")
        self.advance_order_button = ttk.Button(
            controls,
            text="Move to next step",
            command=self._advance_selected_order,
            state="disabled",
        )
        self.advance_order_button.pack(side="left", padx=8)
        if self.user["role"] in ("admin", "cashier"):
            self.record_payment_button = ttk.Button(
                controls, text="Record payment", command=self._record_selected_payment
            )
            self.record_payment_button.configure(state="disabled")
            self.record_payment_button.pack(side="left")
            self.cancel_order_button = ttk.Button(
                controls, text="Cancel unpaid order", command=self._cancel_selected_order
            )
            self.cancel_order_button.configure(state="disabled")
            self.cancel_order_button.pack(side="left", padx=8)

    def _build_menu_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Menu & Pricing")
        tab.columnconfigure(0, weight=3)
        tab.columnconfigure(1, weight=2)
        tab.rowconfigure(2, weight=1)
        ttk.Label(tab, text="Menu & pricing", style="Heading.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )
        filters = ttk.Frame(tab)
        filters.grid(row=1, column=0, sticky="ew", padx=(0, 10), pady=(0, 8))
        ttk.Label(filters, text="Search").pack(side="left", padx=(0, 6))
        self.menu_search_var = tk.StringVar()
        ttk.Entry(filters, textvariable=self.menu_search_var, width=25).pack(side="left", fill="x", expand=True)
        self.menu_count_var = tk.StringVar(value="0 items")
        ttk.Label(filters, textvariable=self.menu_count_var, style="Muted.TLabel").pack(
            side="right", padx=(8, 0)
        )
        self.menu_category_var_filter = tk.StringVar(value="All categories")
        self.menu_category_filter = ttk.Combobox(
            filters,
            textvariable=self.menu_category_var_filter,
            values=("All categories",),
            state="readonly",
            width=19,
        )
        self.menu_category_filter.pack(side="left", padx=(8, 0))
        self.menu_availability_var = tk.StringVar(value="All items")
        ttk.Combobox(
            filters,
            textvariable=self.menu_availability_var,
            values=("All items", "Active", "Inactive"),
            state="readonly",
            width=12,
        ).pack(side="left", padx=(8, 0))
        self.menu_search_var.trace_add("write", lambda *_args: self._apply_menu_filters())
        self.menu_category_var_filter.trace_add("write", lambda *_args: self._apply_menu_filters())
        self.menu_availability_var.trace_add("write", lambda *_args: self._apply_menu_filters())
        self.menu_category_filter.bind(
            "<<ComboboxSelected>>", lambda _event: self._apply_menu_filters()
        )
        self.menu_tree = self._tree(
            tab,
            ("id", "name", "category", "price", "active"),
            ("ID", "Item", "Category", "Price (UGX)", "Active"),
            (45, 170, 105, 110, 65),
        )
        self.menu_tree._wrapper.grid(row=2, column=0, sticky="nsew", padx=(0, 10))
        self.menu_tree.bind("<<TreeviewSelect>>", self._select_menu_item)
        form = ttk.Frame(tab, style="Card.TFrame", padding=14)
        form.grid(row=1, column=1, rowspan=2, sticky="nsew")
        self._menu_item_id = None
        self.menu_name_var = tk.StringVar()
        self.menu_category_var = tk.StringVar(value="General")
        self.menu_price_var = tk.StringVar()
        self.menu_description_var = tk.StringVar()
        for label, variable in (
            ("Name", self.menu_name_var),
            ("Category", self.menu_category_var),
            ("Price (whole UGX)", self.menu_price_var),
            ("Description", self.menu_description_var),
        ):
            ttk.Label(form, text=label).pack(anchor="w", pady=(8, 3))
            ttk.Entry(form, textvariable=variable).pack(fill="x")
        self.save_menu_button = ttk.Button(
            form, text="Save item and price", command=self._save_menu_item
        )
        self.save_menu_button.pack(fill="x", pady=(16, 8))
        self.toggle_menu_button = ttk.Button(
            form, text="Toggle active status", command=self._toggle_menu_item
        )
        self.toggle_menu_button.pack(fill="x")
        ttk.Button(form, text="Clear form", command=self._clear_menu_form).pack(
            fill="x", pady=(8, 0)
        )
        self.refresh_menu_button = ttk.Button(
            tab, text="Refresh menu", command=self._refresh_menu
        )
        self.refresh_menu_button.grid(row=3, column=0, sticky="w", pady=(10, 0))

    def _build_users_tab(self):
        tab = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(tab, text="Staff & Access")
        ttk.Label(tab, text="Staff accounts", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            tab,
            text="Create admin, cashier, and kitchen accounts. Deactivated users cannot sign in.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(3, 12))
        self.user_tree = self._tree(
            tab,
            ("id", "username", "role", "active"),
            ("ID", "Username", "Role", "Active"),
            (80, 260, 180, 100),
        )
        self.user_tree._wrapper.pack(fill="both", expand=True)
        controls = ttk.Frame(tab)
        controls.pack(fill="x", pady=(12, 0))
        self.add_user_button = ttk.Button(
            controls, text="Add staff account", command=self._add_user_dialog
        )
        self.add_user_button.pack(side="left")
        self.toggle_user_button = ttk.Button(
            controls, text="Toggle selected account", command=self._toggle_user
        )
        self.toggle_user_button.pack(side="left", padx=8)
        self.refresh_users_button = ttk.Button(
            controls, text="Refresh", command=self._refresh_users
        )
        self.refresh_users_button.pack(side="right")
        self._refresh_users()

    def _build_qr_tab(self):
        tab = ttk.Frame(self.notebook, padding=20)
        self.notebook.add(tab, text="Customer QR Menu")
        ttk.Label(tab, text="Customer menu & QR code", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(
            tab,
            text="Customers can scan this code on cafe Wi-Fi to view the menu and place an order.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(4, 16))
        self.menu_url = self.settings.public_menu_url.strip()
        if not self.menu_url:
            self.menu_url = "http://{}:{}/".format(_local_address(), self.settings.web_port)
        try:
            image = qrcode.make(self.menu_url)
            image.thumbnail((260, 260))
            self._qr_photo = ImageTk.PhotoImage(image)
            ttk.Label(tab, image=self._qr_photo).pack(anchor="w")
        except Exception as exc:
            logger.exception("Could not generate customer QR code.")
            ttk.Label(tab, text="QR generation failed: {}".format(exc)).pack(anchor="w")
        ttk.Label(tab, text=self.menu_url, style="Heading.TLabel").pack(anchor="w", pady=(10, 6))
        ttk.Button(tab, text="Copy menu link", command=self._copy_menu_url).pack(anchor="w")
        ttk.Label(
            tab,
            text="Phones must be connected to the cafe Wi-Fi. Windows Firewall may need to allow "
                 "TCP port 8765 on the hotspot network. A Public hotspot profile can block incoming "
                 "connections; keep any firewall exception limited to this hotspot. Never expose "
                 "the menu server directly to the public internet.",
            style="Muted.TLabel",
            wraplength=800,
        ).pack(anchor="w", pady=(14, 0))

    def _tree(self, parent, columns, headings, widths):
        wrapper = ttk.Frame(parent)
        wrapper.columnconfigure(0, weight=1)
        wrapper.rowconfigure(0, weight=1)
        tree = ttk.Treeview(wrapper, columns=columns, show="headings", selectmode="browse")
        tree._heading_labels = dict(zip(columns, headings))
        tree._sort_column = None
        tree._sort_descending = False
        for column, heading, width in zip(columns, headings, widths):
            tree.heading(
                column,
                text=heading,
                command=lambda selected=column, target=tree: self._sort_tree(target, selected),
            )
            tree.column(column, width=width, minwidth=40, anchor="w")
        scrollbar = ttk.Scrollbar(wrapper, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        tree._wrapper = wrapper
        return tree

    def _populate_tree(self, tree, rows):
        for child in tree.get_children():
            tree.delete(child)
        for row in rows:
            tree.insert("", "end", values=row)
        if tree._sort_column is not None:
            self._sort_tree(tree, tree._sort_column, toggle=False)

    def _sort_tree(self, tree, column, toggle=True):
        if toggle:
            if tree._sort_column == column:
                tree._sort_descending = not tree._sort_descending
            else:
                tree._sort_column = column
                tree._sort_descending = False
        reverse = tree._sort_descending
        children = list(tree.get_children(""))
        children.sort(key=lambda iid: _tree_sort_key(tree.set(iid, column)), reverse=reverse)
        for index, iid in enumerate(children):
            tree.move(iid, "", index)
        for heading_column, label in tree._heading_labels.items():
            marker = (" ↓" if reverse else " ↑") if heading_column == column else ""
            tree.heading(heading_column, text=label + marker)

    @staticmethod
    def _category_values(items):
        return ("All categories",) + tuple(sorted({item["category"] for item in items}, key=str.casefold))

    def _apply_pos_menu_filters(self):
        if self.pos_menu_tree is None:
            return
        category = self.pos_menu_category_var.get()
        items = _filter_menu_items(
            self._pos_menu_items,
            self.pos_menu_search_var.get(),
            category,
            "Active",
        )
        self.pos_menu_count_var.set(_count_label(len(items), "item"))
        self._populate_tree(
            self.pos_menu_tree,
            [
                (item["id"], item["name"], item["category"], "{:,}".format(item["unit_price"]))
                for item in items
            ],
        )

    def _apply_menu_filters(self):
        if self.menu_tree is None:
            return
        items = _filter_menu_items(
            self._menu_items,
            self.menu_search_var.get(),
            self.menu_category_var_filter.get(),
            self.menu_availability_var.get(),
        )
        self.menu_count_var.set(_count_label(len(items), "item"))
        self._populate_tree(
            self.menu_tree,
            [
                (
                    item["id"],
                    item["name"],
                    item["category"],
                    "{:,}".format(item["unit_price"]),
                    "Yes" if item["is_active"] else "No",
                )
                for item in items
            ],
        )

    def _apply_order_filters(self):
        if self.order_tree is None:
            return
        orders = _filter_orders(
            self._orders,
            self.order_search_var.get(),
            self.order_status_var.get(),
            self.order_source_var.get(),
        )
        self.order_count_var.set(_count_label(len(orders), "order"))
        rows = []
        for order in orders:
            stamp = order["created_at"].astimezone().strftime("%Y-%m-%d %H:%M")
            customer = " · ".join(
                part for part in (order["customer_name"], order["table_label"]) if part
            )
            rows.append(
                (
                    order["id"],
                    stamp,
                    order["source"].upper(),
                    customer or "—",
                    order["items_summary"],
                    order["status"].title(),
                    order["payment_status"].title(),
                    "{:,}".format(order["total"]),
                )
            )
        self._populate_tree(self.order_tree, rows)
        self._update_order_progress()

    def _refresh_pos_menu(self):
        def populate(items):
            self._pos_menu_items = items
            values = self._category_values(items)
            self.pos_menu_category.configure(values=values)
            if self.pos_menu_category_var.get() not in values:
                self.pos_menu_category_var.set("All categories")
            self._apply_pos_menu_filters()

        self._run_async(
            self.service.list_menu_items,
            populate,
            "Loading menu…",
        )

    def _add_to_cart(self):
        selected = self.pos_menu_tree.selection()
        if not selected:
            messagebox.showinfo("Select a menu item", "Choose an item from the menu first.")
            return
        try:
            item_id, name, _category, price = self.pos_menu_tree.item(selected[0], "values")
            quantity = int(self.quantity_var.get())
            if not 1 <= quantity <= 99:
                raise ValueError("Choose a quantity between 1 and 99.")
            item_id = int(item_id)
            if item_id in self._cart and self._cart[item_id]["quantity"] + quantity > 99:
                raise ValueError("The quantity of an item cannot exceed 99.")
            self._cart.setdefault(
                item_id,
                {"name": name, "price": int(price.replace(",", "")), "quantity": 0},
            )["quantity"] += quantity
            self._render_cart()
        except ValueError as exc:
            messagebox.showwarning("Invalid quantity", str(exc))

    def _render_cart(self):
        rows = []
        total = 0
        for item_id, item in self._cart.items():
            rows.append((item_id, item["name"], item["quantity"], "{:,}".format(item["price"])))
            total += item["quantity"] * item["price"]
        self._populate_tree(self.cart_tree, rows)
        self.cart_total_var.set("Total: UGX {:,}".format(total))

    def _remove_from_cart(self):
        selected = self.cart_tree.selection()
        if selected:
            item_id = int(self.cart_tree.item(selected[0], "values")[0])
            self._cart.pop(item_id, None)
            self._render_cart()

    def _submit_pos_order(self):
        try:
            lines = [(item_id, item["quantity"]) for item_id, item in self._cart.items()]
            if not lines:
                raise ValueError("Add at least one menu item to the order.")
        except ValueError as exc:
            messagebox.showwarning("Order", str(exc))
            return
        name = self.customer_name_var.get()
        table = self.table_label_var.get()

        def done(order_id):
            self._cart.clear()
            self._render_cart()
            self.customer_name_var.set("")
            self.table_label_var.set("")
            self._refresh_orders()
            messagebox.showinfo("Order placed", "POS order #{} is in the kitchen queue.".format(order_id))

        self._run_async(
            lambda: self.service.create_order(lines, "pos", name, table),
            done,
            "Submitting order…",
            busy_controls=(self.place_order_button,),
            busy_text="Placing order…",
        )

    def _refresh_orders(self):
        if self.order_tree is None:
            return

        def populate(orders):
            self._orders = orders
            self._apply_order_filters()

        self._run_async(
            lambda: self.service.list_orders(),
            populate,
            "Refreshing orders…",
            busy_controls=(self.refresh_orders_button,),
            busy_text="Loading…",
        )

    def _advance_selected_order(self):
        order_id, status = self._selected_order()
        if order_id is None:
            return
        if status == "Completed" or status == "Cancelled":
            messagebox.showinfo("Order", "This order is already closed.")
            return
        self._run_async(
            lambda: self.service.advance_order(order_id, self.user),
            lambda new_status: (
                self._refresh_orders(),
                self._set_status("Order #{} is {}.".format(order_id, new_status)),
            ),
            "Updating order…",
            busy_controls=(self.advance_order_button,),
            busy_text="Updating…",
        )

    def _update_order_progress(self):
        if self.order_tree is None:
            return
        selected = self.order_tree.selection()
        if not selected:
            self.order_progress_var.set("Select an order to see its next step.")
            self.order_progressbar.configure(value=0)
            self.advance_order_button.configure(text="Move to next step", state="disabled")
            if hasattr(self, "record_payment_button"):
                self.record_payment_button.configure(state="disabled")
            if hasattr(self, "cancel_order_button"):
                self.cancel_order_button.configure(state="disabled")
            return
        values = self.order_tree.item(selected[0], "values")
        status = values[5]
        progress, value, button_text, can_advance = _order_progress(
            status, self.user["role"]
        )
        self.order_progress_var.set(progress)
        self.order_progressbar.configure(value=value)
        self.advance_order_button.configure(
            text=button_text,
            state="normal" if can_advance else "disabled",
        )
        if hasattr(self, "record_payment_button"):
            can_record_payment = (
                values[6] != "Paid" and status != "Cancelled"
                and self.user["role"] in ("admin", "cashier")
            )
            self.record_payment_button.configure(
                state="normal" if can_record_payment else "disabled"
            )
        if hasattr(self, "cancel_order_button"):
            self.cancel_order_button.configure(
                state=(
                    "normal"
                    if _can_cancel_order(status, values[6], self.user["role"])
                    else "disabled"
                )
            )

    def _record_selected_payment(self):
        order_id, _status = self._selected_order()
        if order_id is None:
            return
        method = simpledialog.askstring(
            "Record payment",
            "Payment received by (cash, card, or other):",
            initialvalue="cash",
            parent=self.root,
        )
        if method is None:
            return
        method = method.strip().lower()
        if method not in PAYMENT_METHODS:
            messagebox.showwarning("Payment", "Choose cash, card, or other.")
            return
        selected = self.order_tree.selection()
        total = self.order_tree.item(selected[0], "values")[7]
        if not messagebox.askyesno(
            "Verify payment received",
            "Confirm that UGX {} has been received in full for order #{} by {}. "
            "Only record payment after verifying receipt.".format(total, order_id, method),
            parent=self.root,
        ):
            return

        def done(amount):
            self._refresh_orders()
            messagebox.showinfo(
                "Payment recorded",
                "UGX {:,} recorded as {} for order #{}.\nNo card details were stored.".format(
                    amount, method, order_id
                ),
            )

        self._run_async(
            lambda: self.service.record_payment(order_id, method, self.user),
            done,
            "Recording payment…",
            busy_controls=(self.record_payment_button,),
            busy_text="Recording…",
        )

    def _cancel_selected_order(self):
        order_id, _status = self._selected_order()
        if order_id is None:
            return
        selected = self.order_tree.selection()
        values = self.order_tree.item(selected[0], "values")
        if not _can_cancel_order(values[5], values[6], self.user["role"]):
            messagebox.showwarning(
                "Order cannot be cancelled",
                "Only active, unpaid orders can be cancelled here. Paid orders require "
                "the cafe's separate refund process.",
                parent=self.root,
            )
            return
        if not messagebox.askyesno(
            "Cancel unpaid order",
            "Cancel order #{}? It will be removed from the active kitchen queue. "
            "This cannot be undone.".format(order_id),
            parent=self.root,
        ):
            return

        def done(_result):
            self._refresh_orders()
            self._set_status("Order #{} was cancelled.".format(order_id))

        self._run_async(
            lambda: self.service.cancel_order(order_id, self.user),
            done,
            "Cancelling order…",
            busy_controls=(self.cancel_order_button,),
            busy_text="Cancelling…",
        )

    def _selected_order(self):
        selected = self.order_tree.selection()
        if not selected:
            messagebox.showinfo("Select an order", "Choose an order first.")
            return None, None
        values = self.order_tree.item(selected[0], "values")
        return int(values[0]), values[5]

    def _refresh_menu(self):
        def populate(items):
            self._menu_items = items
            values = self._category_values(items)
            self.menu_category_filter.configure(values=values)
            if self.menu_category_var_filter.get() not in values:
                self.menu_category_var_filter.set("All categories")
            self._apply_menu_filters()

        self._run_async(
            lambda: self.service.list_menu_items(active_only=False),
            populate,
            "Loading menu…",
            busy_controls=(self.refresh_menu_button,),
            busy_text="Loading…",
        )

    def _select_menu_item(self, _event):
        selected = self.menu_tree.selection()
        if not selected:
            return
        item_id = int(self.menu_tree.item(selected[0], "values")[0])
        item = next((item for item in self._menu_items if item["id"] == item_id), None)
        if item is not None:
            self._fill_menu_form(item)

    def _fill_menu_form(self, item):
        self._menu_item_id = item["id"]
        self.menu_name_var.set(item["name"])
        self.menu_category_var.set(item["category"])
        self.menu_price_var.set(str(item["unit_price"]))
        self.menu_description_var.set(item["description"])

    def _clear_menu_form(self):
        self._menu_item_id = None
        self.menu_name_var.set("")
        self.menu_category_var.set("General")
        self.menu_price_var.set("")
        self.menu_description_var.set("")
        self.menu_tree.selection_remove(self.menu_tree.selection())

    def _save_menu_item(self):
        values = (
            self._menu_item_id,
            self.menu_name_var.get(),
            self.menu_category_var.get(),
            self.menu_description_var.get(),
            self.menu_price_var.get(),
        )
        self._run_async(
            lambda: self.service.save_menu_item(*values),
            lambda _item_id: (self._refresh_menu(), self._refresh_pos_menu(), self._set_status("Menu item saved.")),
            "Saving menu item…",
            busy_controls=(self.save_menu_button,),
            busy_text="Saving…",
        )

    def _toggle_menu_item(self):
        selected = self.menu_tree.selection()
        if not selected:
            messagebox.showinfo("Select an item", "Choose a menu item first.")
            return
        item_id = int(self.menu_tree.item(selected[0], "values")[0])
        current_active = self.menu_tree.item(selected[0], "values")[4] == "Yes"
        self._run_async(
            lambda: self._set_menu_item_active(item_id, current_active),
            lambda _result: (self._refresh_menu(), self._refresh_pos_menu()),
            "Updating menu item…",
            busy_controls=(self.toggle_menu_button,),
            busy_text="Updating…",
        )

    def _set_menu_item_active(self, item_id, currently_active):
        item = next(
            item for item in self.service.list_menu_items(active_only=False)
            if item["id"] == item_id
        )
        self.service.save_menu_item(
            item_id,
            item["name"],
            item["category"],
            item["description"],
            item["unit_price"],
            not currently_active,
        )

    def _refresh_users(self):
        if self.user_tree is None:
            return
        self._run_async(
            lambda: self.service.list_users(),
            lambda users: self._populate_tree(
                self.user_tree,
                [
                    (user["id"], user["username"], user["role"].title(),
                     "Yes" if user["is_active"] else "No")
                    for user in users
                ],
            ),
            "Loading staff…",
            busy_controls=(self.refresh_users_button,),
            busy_text="Loading…",
        )

    def _add_user_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Add staff account")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=20)
        frame.pack(fill="both", expand=True)
        username = tk.StringVar()
        password = tk.StringVar()
        role = tk.StringVar(value="cashier")
        for label, variable, hidden in (
            ("Username", username, ""),
            ("Password (at least 10 characters)", password, "•"),
        ):
            ttk.Label(frame, text=label).pack(anchor="w", pady=(8, 3))
            ttk.Entry(frame, textvariable=variable, show=hidden).pack(fill="x")
        ttk.Label(frame, text="Role").pack(anchor="w", pady=(8, 3))
        ttk.Combobox(frame, textvariable=role, values=ROLES, state="readonly").pack(fill="x")

        def save():
            user_values = (username.get(), password.get(), role.get())
            if not user_values[0] or len(user_values[1]) < 10:
                messagebox.showwarning(
                    "Staff account", "Enter a username and a password of at least 10 characters.",
                    parent=dialog,
                )
                return
            self._run_async(
                lambda: self.service.create_user(*user_values),
                lambda _user: (dialog.destroy(), self._refresh_users()),
                "Creating staff account…",
                busy_controls=(save_button, cancel_button),
                busy_text="Creating…",
            )

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(16, 0))
        cancel_button = ttk.Button(buttons, text="Cancel", command=dialog.destroy)
        cancel_button.pack(side="right")
        save_button = ttk.Button(buttons, text="Create account", command=save)
        save_button.pack(side="right", padx=(0, 8))
        dialog.bind("<Return>", lambda _event: save())

    def _toggle_user(self):
        selected = self.user_tree.selection()
        if not selected:
            messagebox.showinfo("Select a user", "Choose a staff account first.")
            return
        values = self.user_tree.item(selected[0], "values")
        user_id, username, _role, active = values
        new_active = active != "Yes"
        action = "activate" if new_active else "deactivate"
        if not messagebox.askyesno(
            "Confirm account change", "Do you want to {} {}?".format(action, username)
        ):
            return
        self._run_async(
            lambda: self.service.set_user_active(int(user_id), new_active, self.user["id"]),
            lambda _result: self._refresh_users(),
            "Updating staff account…",
            busy_controls=(self.toggle_user_button,),
            busy_text="Updating…",
        )

    def _copy_menu_url(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.menu_url)
        self._set_status("Customer menu link copied.")

    def _start_web_server(self):
        try:
            self._web_server.start()
            self.root.after(0, lambda: self._set_status("Customer QR menu is online."))
        except OSError:
            logger.exception("Could not start the customer QR menu server.")
            self.root.after(
                0,
                lambda: messagebox.showerror(
                    "QR menu unavailable",
                    "Could not start the customer menu server on port {}. "
                    "Check that the port is free and Windows Firewall allows Python "
                    "on the cafe's private network.".format(self.settings.web_port),
                    parent=self.root,
                ),
            )

    def _set_status(self, message):
        self._status_var.set(message)
        if hasattr(self, "login_status_var") and not hasattr(self, "progressbar"):
            self.login_status_var.set(message)

    def _run_async(
        self,
        work,
        on_success,
        status,
        on_error=None,
        busy_controls=(),
        busy_text="Working…",
    ):
        for control in busy_controls:
            if getattr(control, "_pos_operation_busy", False):
                logger.info("Ignored duplicate click while busy: %s", status)
                return

        control_states = []
        for control in busy_controls:
            control_states.append(
                (control, control.cget("state"), control.cget("text"))
            )
            control._pos_operation_busy = True
            control.configure(state="disabled", text=busy_text)

        start_progress = self._busy_operations == 0
        self._busy_operations += 1
        self.root.configure(cursor="watch")
        self._set_status(status)
        if hasattr(self, "progressbar") and start_progress:
            self.progressbar.pack(side="right", padx=(12, 0))
            self.progressbar.start(12)
        started_at = time.monotonic()
        logger.info("Started UI operation: %s", status)

        def finish_operation():
            for control, previous_state, previous_text in control_states:
                try:
                    control.configure(state=previous_state, text=previous_text)
                    control._pos_operation_busy = False
                except tk.TclError:
                    logger.debug("Busy control was closed before operation finished.")
            self._busy_operations = max(0, self._busy_operations - 1)
            if self._busy_operations == 0:
                try:
                    self.root.configure(cursor="")
                except tk.TclError:
                    pass
                if hasattr(self, "progressbar"):
                    self.progressbar.stop()
                    self.progressbar.pack_forget()
                if self._status_var.get() == status:
                    self._set_status("Ready")

        def worker():
            try:
                result = work()
            except Exception as exc:
                logger.exception("UI operation failed: %s", status)
                message = str(exc) if isinstance(exc, ValueError) else (
                    "The operation could not be completed. See the terminal and "
                    "multitech_cafe.log for details."
                )
                def deliver_failure(error_message=message):
                    finish_operation()
                    deliver_error = on_error or self._show_error
                    deliver_error(error_message)

                self.root.after(0, deliver_failure)
                return
            logger.info(
                "Completed UI operation: %s (%.2f seconds).",
                status,
                time.monotonic() - started_at,
            )

            def deliver_success():
                finish_operation()
                try:
                    on_success(result)
                except Exception:
                    logger.exception("UI completion callback failed: %s", status)
                    self._show_error(
                        "The operation finished, but the screen could not update. "
                        "See the terminal and multitech_cafe.log for details."
                    )

            self.root.after(0, deliver_success)

        threading.Thread(target=worker, daemon=True).start()

    def _show_error(self, message):
        self._set_status("An operation failed.")
        messagebox.showerror("Could not complete operation", message, parent=self.root)

    def _close(self):
        try:
            self._web_server.stop()
        except OSError:
            logger.exception("Could not stop the QR menu server cleanly.")
        self.root.destroy()
