# Multitech Cafe POS

A Python/Tkinter point-of-sale for Multitech Cafe at Multitech Business School,
Kampala. Staff use the desktop app; customers use a phone browser to scan the
QR menu and submit orders over the cafe's local Wi-Fi.

## Features

- Staff sign-in with admin, cashier, and kitchen roles.
- Menu and UGX pricing management.
- POS order entry and customer QR ordering.
- Kitchen order states: pending, preparing, ready, completed, and cancelled,
  with role-aware progress and next-step guidance in the staff app.
- Active admins and cashiers can cancel unpaid, unfinished orders. Paid orders
  cannot be cancelled in-app because refunds are not processed or tracked.
- Manual cash/card/other payment recording. The app does not process payments
  or collect/store card details.
- Private customer order tracking links with automatic status refresh; payment
  is shown as confirmed only after authorized staff record receipt.
- Retry-safe QR order submission so a repeated form post cannot create a
  duplicate order.
- PostgreSQL storage for staff, menu, orders, and payments.

## Setup on Windows

Requires Python 3.11+, Tkinter, and a PostgreSQL database. Tkinter is included
in the standard Windows Python installer. A local PostgreSQL 18 installation
is present, and the app also supports a hosted Neon PostgreSQL database.

1. From this project folder, install the Python dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env`:

   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```

3. For Neon, set `DATABASE_URL` in `.env` to a **freshly rotated** Neon
   connection string. The database role must be allowed to create tables.
   Keep `.env` private; it is excluded from version control. Do not put
   credentials in source code or share them in chat.

   For local PostgreSQL instead, leave `DATABASE_URL` empty, set `PGPASSWORD`,
   start the Windows service from an elevated PowerShell, and create the
   database:

   ```powershell
   Start-Service -Name 'postgresql-x64-18'
   & 'C:\Program Files\PostgreSQL\18\bin\createdb.exe' -U postgres multitech_cafe
   ```

4. Verify the configured PostgreSQL connection, then create the first admin
   and launch the app:

   ```powershell
   python -m multitech_cafe check-db
   python -m multitech_cafe create-admin
   python -m multitech_cafe
   ```

   The application creates its tables automatically. Admins can create
   cashier and kitchen accounts in **Staff & Access**.

   On first startup, the app adds an editable starter menu of more than 100
   sample items and UGX prices across breakfast, brunch, lunch, dinner, local
   dishes, pizza, drinks, smoothies, desserts, and more. Existing menu items
   and their prices are preserved; review the sample items and adjust prices
   and availability in **Menu & Pricing** before serving customers.

Application logs are written both to the PowerShell terminal and to
`multitech_cafe.log` in the project folder. Log files rotate automatically.

The POS menu and Menu & Pricing screens support live text search, category
filters, and sortable table headings. The orders screen supports search by
order/customer/item, status and source filters, and sortable columns. During
database actions, the active button is disabled and the footer shows a
progress indicator until the operation completes.

## Customer QR ordering

Keep the POS computer and customers' phones on the same trusted cafe Wi-Fi.
The admin app selects the computer's active network address for its QR code
(instead of a link-local address) and displays the menu URL. Restart the app
after switching Wi-Fi/hotspots so it can refresh that address. If the
computer's Wi-Fi address changes, set `CAFE_PUBLIC_MENU_URL` in `.env` to the
new stable address, then print the displayed QR code again. The customer page
is responsive for phones and includes locally generated, category-themed
vector illustrations; it does not fetch third-party images.

Windows Firewall can block incoming connections when a hotspot network is
classified as **Public**. If the phone still cannot open the menu after using
the updated QR code, an administrator can add a rule scoped to the hotspot
subnet (replace the example subnet if it changes):

```powershell
New-NetFirewallRule -DisplayName 'Multitech Cafe QR Menu (Hotspot)' `
  -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8765 `
  -RemoteAddress 192.168.43.0/24 -Profile Public
```

This permits access only from devices on that hotspot subnet. Do not expose
port 8765 to the public internet. Customers can browse the menu and send
orders to the shared kitchen queue; staff record payment at the counter.

Customers receive a private tracking link after submitting an order. It shows
the current kitchen step, order items and total, and whether staff have
recorded payment; active orders refresh automatically. The link acts like a
password, so customers should keep it private. Customers still pay cafe staff
at the counter: the app does not accept or verify card/mobile-money payments.

This initial QR server uses plain HTTP and is intended only for the cafe's
trusted local network. Do not expose port 8765 to the public internet.

## Restaurant contact

Multitech Cafe

Multitech Business School, Kampala

+256757534897 / +256764737028

multitechcafe@gmail.com
