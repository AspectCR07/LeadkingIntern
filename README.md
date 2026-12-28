<p align="center">
  <img src="docs/media/hero.svg" alt="Leadking Suite: one app for the whole freight office" width="100%">
</p>

<p align="center"><img src="docs/media/badges.svg" alt="Runs on Windows, works with Outlook. Python 3.13, SQLite and three.js" width="86%"></p>

<p align="center">
  <a href="#watch-it-work">Watch it work</a> &nbsp;|&nbsp;
  <a href="#what-is-inside">What is inside</a> &nbsp;|&nbsp;
  <a href="#screens">Screens</a> &nbsp;|&nbsp;
  <a href="#put-it-on-the-office-pcs">Install</a> &nbsp;|&nbsp;
  <a href="#for-developers">For developers</a>
</p>

Leadking Suite runs the daily work of a freight forwarding office: bookings, deadlines, documents, customer messages, quotations, container loading and payments. One PC in the office keeps the data, and every other PC works on it live over the office network.

It was built for a family-owned freight company during an internship there. It replaces four separate tools (a workflow dashboard, a quotation program, a document generator and a loading visualiser) with one app and one installer.

<p align="center"><b><a href="https://github.com/AspectCR07/LeadkingIntern/releases/latest/download/LeadkingSuiteSetup.exe">Download the installer for Windows</a></b> (29 MB). Then follow the <a href="INSTALL.md">setup guide</a>. The installer has no paid certificate, and Kaspersky blocked versions 1.1.0 and 1.2.0 because of how they behaved. The installer was changed for this in 1.2.1, but Kaspersky has not confirmed it, so try it on one PC first.</p>

## Watch it work

<p align="center">
  <a href="docs/media/demo.mp4"><img src="docs/media/demo.gif" alt="A walk through the app: the home map, filling a shipment from a PDF, making documents, a message for Outlook, two PCs in sync, tracking and planning, 3D loading, a quotation and the accounts" width="100%"></a>
</p>
<p align="center"><b><a href="docs/media/demo.mp4">Play the full HD video</a></b> (76 seconds, no sound). All companies and shipments in it are invented.</p>

## What is inside

<p align="center"><img src="docs/media/features.svg" alt="Shipments, documents, quotations, 3D loading, stuffing reports, deadlines, messages, accounts and HS codes" width="100%"></p>

### From one PDF to four documents

<p align="center"><img src="docs/media/documents.svg" alt="A checklist PDF fills the form, which makes four Excel documents" width="100%"></p>

Drop a customs checklist, invoice or packing list on a new shipment. The app reads it and marks every box it filled in yellow, so it is easy to check. The BL or AWB instruction, billing sheet, invoice and packing list then come out in the office's own Excel formats. So does the cargo arrival notice cum invoice, for sea and air, with GST and the amount in words worked out from the charges. If the shipment changes later, its older documents are marked and can be remade with one click.

### Told before it is late

Give a shipment its cut-offs, or the last free day of an import container, and the home screen warns early: amber when a date is near, red when it is due. Each shipment also lists the papers still to come from the customer, and **My work** shows each person only their own shipments.

### Messages, ready in Outlook

<p align="center"><img src="docs/media/outlook.png" alt="A message telling the customer that the ship has sailed, ready to open in Outlook" width="86%"></p>

Choose what to tell the customer, such as "Sailed" or "Arrived". The app writes the message with the vessel, containers and dates, and opens it in Outlook with the files attached. It can also ask for missing papers, send a quotation or remind about a bill. Nothing is ever sent by itself: a person reads it and presses Send.

### Track it, plan the next one

<p align="center"><img src="docs/media/track.png" alt="Open shipments with links to track their containers, air waybills, ships and flights" width="86%"></p>

**Track and plan** lists every open shipment with its containers, air waybill, ship or flight. One click copies the number and opens the shipping line's, airline's or live map page. Enter the new dates once, and every PC has them.

<p align="center"><img src="docs/media/plan.png" alt="Sailings from Chennai to Antwerp with their dates and cut-offs" width="86%"></p>

To plan, enter where the cargo starts and where it goes. The app shows the sailings or flights on the office's shared list, the ones used on that route before and how long they took, and free pages to look up more. Schedules can be pasted in from Excel, and a sailing becomes a shipment with its dates filled in. Everything here is free: there is no paid service and no limit in the app.

### Who owes what

<p align="center"><img src="docs/media/accounts.png" alt="Unpaid bills grouped by customer, with their age" width="86%"></p>

Record payments and TDS against each bill. The Accounts page groups what is still to come by customer and age, and makes a monthly report in Excel with shipments, containers, bills and payments.

### Every PC on the same page

<p align="center"><img src="docs/media/network.svg" alt="Office PCs connected live to one main PC, with a daily backup" width="100%"></p>

The other PCs find the main PC by themselves. A step ticked on one screen appears on the others without a refresh. The main PC backs itself up every day, and also to a USB drive if you give it one. If that PC ever dies, a new one can carry on from the USB copy.

### Nobody overwrites anybody

<p align="center"><img src="docs/media/merge.svg" alt="Edits by two people to the same shipment are combined" width="100%"></p>

### The right HS code, from the real tariff

<p align="center"><img src="docs/media/hscodes.png" alt="Codes suggested for cotton bath towels, with reasons, next to a search of the tariff" width="86%"></p>

Describe a product and the app suggests Indian 8-digit codes, best first, with the reason for each and the questions that could change the answer. Google Gemini does the reasoning, but it may only choose from the 13,000 lines of the tariff list inside the app, so it cannot invent a code. Codes the office used before for similar goods are shown first. A code on a shipment that is not in the list is pointed out.

This is one of the few things that use the internet (the others are today's dollar rate and the tracking and schedule pages), and it needs a [Gemini key](INSTALL.md#6-turn-on-the-online-hs-code-finder). Without either, a word search of the tariff still works. The customs broker confirms the code before filing.

## Screens

<table>
  <tr>
    <td width="50%"><img src="docs/media/shipment.png" alt="A shipment with its route, steps, files and history"><br><b>Shipment.</b> Route, steps, files and history in one place.</td>
    <td width="50%"><img src="docs/media/loading.png" alt="A 40 foot container being loaded in 3D"><br><b>Container loading.</b> Import a packing list and follow the plan step by step.</td>
  </tr>
  <tr>
    <td><img src="docs/media/quotation.png" alt="A quotation with rates for two ports"><br><b>Quotation.</b> Edit the rates, then send, print or save as Excel. Once accepted, it becomes a shipment.</td>
    <td><img src="docs/media/board.png" alt="Sea export shipments"><br><b>Department view.</b> Every open shipment and the step it is waiting for.</td>
  </tr>
  <tr>
    <td><img src="docs/media/home.png" alt="Home screen in the light theme"><br><b>Home.</b> Where every shipment is waiting, and what needs attention.</td>
    <td><img src="docs/media/home-dark.png" alt="Home screen in the dark theme"><br><b>Dark theme.</b> Each PC remembers its own choice.</td>
  </tr>
</table>

## Put it on the office PCs

| Step | Where | What to do |
| :---: | --- | --- |
| **1** | The most reliable PC | [Download](https://github.com/AspectCR07/LeadkingIntern/releases/latest/download/LeadkingSuiteSetup.exe) and run `LeadkingSuiteSetup.exe`, then choose **The main PC** |
| **2** | Every other PC | Run the same file and choose **Another office PC** |
| **3** | The main PC | Plug in a USB drive and turn on the second backup |

The full guide, written for office staff, is in **[INSTALL.md](INSTALL.md)**. The main PC needs 64-bit Windows 10 or 11 and must stay on while others work. The other PCs can also run Windows 7. Older versions are under [Releases](https://github.com/AspectCR07/LeadkingIntern/releases).

> [!IMPORTANT]
> The app is made for a trusted office network. Traffic between the PCs is not encrypted, so do not open its port to the internet.

## For developers

<p align="center"><img src="docs/media/architecture.svg" alt="Launcher and browser window on each PC, a Python server on the main PC, SQLite and backups" width="100%"></p>

### Run it

```powershell
python -m venv build\venv
build\venv\Scripts\pip install -r requirements.txt
build\venv\Scripts\python server\main.py run --data build\data --port 8430 --discovery 8431
```

Open http://localhost:8430 and create the first account. Try it with the invented papers in [samples](samples). Changes to `web/` show after a reload; there is nothing to compile.

### Test it

```powershell
build\venv\Scripts\python -m unittest discover tests
node tests\packing.test.mjs
node tests\logic.test.mjs
node tests\track.test.mjs
```

### Build the installer

Needs Python 3.13 (64-bit) and [Inno Setup](https://jrsoftware.org/isdl.php). The result is `dist\LeadkingSuiteSetup.exe`. The server runs on the official, signed Python, which the script downloads and checks. It is not packed into an .exe, because antivirus programs often report those.

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

<details>
<summary><b>Where things are</b></summary>

| Folder | What it holds |
| --- | --- |
| `server/` | `lk/server.py` API, live updates and discovery. `lk/db.py` storage. `lk/parsers.py` reads PDFs and Excel files. `lk/hscodes.py` finds HS codes in the list in `data/`, which `data/make_hs_list.py` rebuilds from the GST portal's HSN list and the UN's HS 2022 headings. `lk/documents.py` fills the formats in `templates/`, and `lk/notices.py` makes the arrival notice cum invoice. `lk/accounts.py` adds up bills and payments. `lk/trips.py` keeps the list of sailings and flights. `lk/mail.py` hands messages to Outlook. `lk/backup.py` and `lk/legacy.py` handle backups and the old dashboard's data |
| `web/` | The screens, as plain JavaScript modules. `logic.js` holds the deadlines and message wording. `track.js` holds the addresses of the tracking and schedule pages. `packing.js` plans the loading and `scene.js` draws it in 3D |
| `launcher/` | The desktop program that finds the main PC, opens the app window and fills in Outlook messages |
| `installer/` | Inno Setup script and icon |
| `samples/` | An invented checklist and packing list, and the script that makes them |
| `tests/` | Server, document, accounts, message and packing tests |

</details>

<details>
<summary><b>How it stays safe</b></summary>

- Passwords are stored as salted scrypt hashes, and first passwords must be changed.
- Each save carries the version it was based on. A save on top of someone else's change is merged or refused, never silently written.
- Installed for everyone, the server runs under Windows' restricted Local Service account.
- Its firewall rules accept only the local subnet, on TCP 8420 and UDP 8421.
- The pages load nothing from outside the main PC.

</details>

---

<p align="center">Made by <b>Mitthilesh</b>. Uses <a href="https://threejs.org">three.js</a> and <a href="https://github.com/parallax/jsPDF">jsPDF</a>, whose licences are in <a href="web/vendor">web/vendor</a>.</p>
