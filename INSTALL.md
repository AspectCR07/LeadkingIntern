# Setting up Leadking Suite in the office

You need the file `LeadkingSuiteSetup.exe` on a USB stick. Use version 1.2.1 or newer: Kaspersky reported 1.1.0 and 1.2.0 as a trojan. Allow about 15 minutes for the main PC and 2 minutes for each other PC.

## 1. Choose the main PC

The main PC keeps all shipments and files. Choose the newest or most reliable one. It needs 64-bit Windows 10 or 11, and it must be on and connected to the office network whenever others are working.

## 2. Install it on the main PC

**Antivirus:** if an antivirus program reports the app, stop. Do not switch the antivirus off and do not add an exception. Note the name of the threat and the file, uninstall the app, and pass the note on to whoever looks after it. Always try a new version on one PC before the others.

1. Run `LeadkingSuiteSetup.exe`. If Windows shows "Windows protected your PC", choose **More info**, then **Run anyway**. This appears because the app has no paid certificate.
2. Choose **Install for all users**. The other choice, for one user, also works, but then the main PC only shares its data after someone has opened Leadking Suite on it. Do that every time the PC has been restarted.
3. Choose **The main PC (only one in the office)** and finish.
4. The app opens. Enter your name and a password. This is the administrator account, so keep the password safe.
5. Leave **Also add Desk 1 to Desk 4** ticked if you want ready-made accounts. Their first password is the same as the username (`desk1`, `desk2` and so on), and each person must choose a new one when they first sign in. Have everyone do this on the first day.

Then in Windows:

- **Settings, System, Power:** set sleep to **Never** when plugged in. If this PC sleeps, the others lose contact.
- **Settings, Network:** set the office network to **Private**.

## 3. Install it on the other PCs

1. Run the same file.
2. Choose **Another office PC** and finish.
3. Open **Leadking Suite** from the desktop. It finds the main PC by itself. Sign in.

If it does not find the main PC, look at the main PC under **Administration, Settings**. An address such as `http://192.168.1.20:8420` is shown there. Type it into the box, or open it in Edge or Chrome.

### PCs with Windows 7

These work as **Another office PC**, not as the main PC. Each needs:

- **Chrome or Edge.** Version 109 is the last one for Windows 7, and the app works in it. Internet Explorer does not work.
- **Microsoft .NET Framework 4 or newer.** Most Windows 7 PCs have it. If not, the installer says so. Get version 4.8 from Microsoft and run the installer again.

A PC that cannot run the installer can still use the main PC's address in Edge or Chrome. Only the button that opens Outlook will not work there; use **Copy the text** instead.

### The first message to Outlook

The first time someone chooses **Open in Outlook**, the browser asks whether to open Leadking Suite. Choose **Open**. The message appears in Outlook, filled in. Read it, then press Send. The app never sends anything by itself.

Try this once on every PC, with your own address in the **To** box. Outlook must be installed and have its email account set up.

Outlook does not add its own signature to these messages. Under **Administration, Settings**, enter the lines to put under the sender's name.

## 4. Turn on the second backup

The main PC backs up its data every day, but on its own disk. If that disk fails, both are gone. Plug in a USB drive, open **Administration, Backups**, and enter its folder, for example `E:\`. From then on it keeps a second copy there.

## 5. Bring over the old dashboard

On the main PC, open **Administration, Settings, Bring over the old dashboard** and enter the folder that contains `db.json`. If that folder is inside Desktop, Documents or Downloads, copy it to `C:\` first, because the app is not allowed to look inside personal folders. Shipments, steps, history and files are copied, and the old folder is not changed. People from the old dashboard come over as ordinary staff and choose a new password when they first sign in.

## 6. Turn on the online HS code finder

The page **HS codes** can search the tariff by word without internet. To let it suggest codes from a description, the main PC needs internet and a Gemini key:

1. Open `https://aistudio.google.com/apikey`, sign in with a Google account and create a key.
2. In the app, open **Administration, Settings, Online HS code finder**, paste the key and choose **Try and save**. Every PC can now use it. No PC shows the key again, but the backups contain it, so keep the USB drive safe.

A free key gives about 20 answers a day from each of Google's three stronger models, then the app uses a lighter one and says so. Google may use what is typed with a free key to improve its products. For heavy use, turn on billing for the key in Google AI Studio. Only the product description is sent, so do not type customer names there.

## Day to day

- **New shipment:** choose **New shipment**, then drop the checklist PDF on the page. Check the yellow boxes and save.
- **Deadlines:** open the shipment and choose **Set dates**. The home screen shows what is due.
- **Papers:** on the shipment, mark each paper as received or add the file. **Ask for them** writes to the customer about the rest. An administrator can change the usual list of papers under **Administration**.
- **Tell the customer:** choose it on the shipment, pick what to say, and open it in Outlook. The app remembers the email address in the **Address book**.
- **Track a shipment:** open **Track and plan**, or the shipment itself, and click the container, air waybill, ship or flight. Its page opens in the browser and the number is already copied, so press Ctrl+V if the page asks for it. If the page does not work, choose **Other site** on the shipment. Then choose **New dates** and enter what you found.
- **Find a ship or flight:** open **Track and plan, Find a ship or flight**, and enter the start and the destination. If the list is empty, open one of the free pages below it, then choose **Add sailings** or **Add flights** and enter what you found. Schedules that shipping lines send in Excel can be pasted in. Choose **Use it** to put one on a shipment. A schedule does not promise space, so confirm it when you book.
- **My work:** shows shipments where **Handled by** is your name.
- **Bills and payments:** enter the bill on the shipment, then **Record payment** when money arrives. If the customer kept back TDS, enter it too. **Accounts** shows who owes what and makes the monthly Excel report. Everyone who can sign in can see it.
- **Quotation accepted:** open the quotation and choose **Make a shipment**.
- **HS code:** choose **Find HS code** in the Goods part of a shipment, or open the **HS codes** page. Describe material, use and how it is made. Confirm the code with the customs broker.
- **Documents:** open the shipment and choose **Make documents**. If the shipment changes later, the file is marked as older and one click remakes it.
- **Arrival notice cum invoice:** enter the charges under Billing, then choose it under **Make documents**. Exports get a departure notice. To send it as a PDF, open it in Excel and choose **Save as, PDF**. An administrator enters our GST number once under **Administration, Settings**.
- **Two people on one shipment:** each sees that the other is editing. Different boxes are combined. If both changed the same box, the app asks which to keep.
- **Forgotten password:** an administrator sets a new one under **Administration, People**.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| "Lost contact with the main PC" | Check that the main PC is on, awake and connected. The app reconnects by itself |
| "The main PC was not found" | As above, then type the address by hand. If the address opens on the main PC but not on others, the network is probably set to Public, or an antivirus firewall is blocking port 8420 |
| The HS code finder says its results come from a word search only | The reason is written beside it: no key, no internet on the main PC, or today's free questions are used up |
| Outlook does not open | Install the app on that PC, or run the installer again. Until then choose **Copy the text** and paste it into a new message |
| A tracking page does not open or cannot find the number | Check that this PC has internet, then choose **Other site** on the shipment. Shipping lines sometimes change their pages |
| Something was entered wrongly in bulk | **Administration, Backups, Restore**. The present state is saved first, so you can go back |
| The main PC has to be replaced | Install the app as the main PC on the new one. On the first screen choose **This PC replaces an old main PC** and enter the USB drive with the second backup |

To update, run a newer `LeadkingSuiteSetup.exe` on each PC, starting with the main one. Removing the app keeps the data.
