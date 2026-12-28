// Which public page can answer "where is it?", worked out from the numbers on a shipment. No screen code here.
// Every address is a free page of the shipping line or of a public service. The app itself sends nothing: the person opens the page.
// `n` puts the number into the address. Where a page does not take it, the number is copied and can be pasted.
export const LINES = [
  { name: 'Maersk', re: /maersk|sealand|hamburg.?s[uü]d/i, bl: ['MAEU', 'MAEI', 'SUDU'], box: 'MAEU MSKU MRKU MRSU SUDU HASU', url: n => 'https://www.maersk.com/tracking/' + n, plan: 'https://www.maersk.com/schedules/' },
  { name: 'MSC', re: /\bmsc\b|mediterranean ship/i, bl: ['MSCU', 'MEDU'], box: 'MSCU MEDU MSMU MSDU', url: () => 'https://www.msc.com/en/track-a-shipment', plan: 'https://www.msc.com/en/search-a-schedule' },
  { name: 'CMA CGM', re: /cma|cgm|\bapl\b|\banl\b/i, bl: ['CMDU', 'APLU'], box: 'CMAU CGMU ECMU APHU APZU', url: n => 'https://www.cma-cgm.com/ebusiness/tracking/search?SearchBy=Container&Reference=' + n, plan: 'https://www.cma-cgm.com/ebusiness/schedules' },
  { name: 'Hapag-Lloyd', re: /hapag|\bhlag\b|\buasc\b/i, bl: ['HLCU'], box: 'HLXU HLBU HLCU UACU', url: n => 'https://www.hapag-lloyd.com/en/online-business/track/track-by-container-solution.html?container=' + n, plan: 'https://www.hapag-lloyd.com/en/online-business/schedule/interactive-schedule/interactive-schedule-solution.html' },
  { name: 'ONE', re: /\bone\b|ocean network/i, bl: ['ONEY'], box: 'ONEU NYKU KKFU', url: n => 'https://ecomm.one-line.com/one-ecom/manage-shipment/cargo-tracking?trakNoParam=' + n },
  { name: 'Evergreen', re: /evergreen/i, bl: ['EGLV'], box: 'EGHU EGSU EISU EMCU EITU', url: () => 'https://www.shipmentlink.com/' },
  { name: 'COSCO', re: /cosco/i, bl: ['COSU'], box: 'CCLU CBHU CSNU CSLU COSU', url: n => 'https://elines.coscoshipping.com/ebusiness/cargoTracking?trackingType=CONTAINER&number=' + n },
  { name: 'OOCL', re: /oocl|orient overseas/i, bl: ['OOLU'], box: 'OOLU OOCU', url: () => 'https://www.oocl.com/' },
  { name: 'HMM', re: /\bhmm\b|hyundai/i, bl: ['HDMU'], box: 'HDMU HMMU KOCU', url: () => 'https://www.hmm21.com/' },
  { name: 'Yang Ming', re: /yang.?ming/i, bl: ['YMLU', 'YMJA'], box: 'YMLU YMMU', url: () => 'https://www.yangming.com/' },
  { name: 'ZIM', re: /\bzim\b/i, bl: ['ZIMU'], box: 'ZIMU ZCSU', url: n => 'https://www.zim.com/tools/track-a-shipment?consnumber=' + n },
  { name: 'PIL', re: /\bpil\b|pacific international/i, bl: ['PABV', 'PCIU'], box: 'PCIU PILU', url: () => 'https://www.pilship.com/' },
  { name: 'Wan Hai', re: /wan.?hai/i, bl: ['WHLC'], box: 'WHLU WHSU WHLC', url: () => 'https://www.wanhai.com/' },
];
const AWB = { '001': 'American Airlines', '006': 'Delta', '014': 'Air Canada', '016': 'United', '020': 'Lufthansa', '023': 'FedEx', '057': 'Air France', '065': 'Saudia', '071': 'Ethiopian', '072': 'Gulf Air', '074': 'KLM', '081': 'Qantas', '098': 'Air India', '112': 'China Cargo', '125': 'British Airways', '131': 'Japan Airlines', '141': 'flydubai', '157': 'Qatar Airways', '160': 'Cathay Pacific', '172': 'Cargolux', '176': 'Emirates', '180': 'Korean Air', '205': 'ANA', '217': 'Thai Airways', '229': 'Kuwait Airways', '232': 'Malaysia Airlines', '235': 'Turkish Airlines', '297': 'China Airlines', '312': 'IndiGo', '406': 'UPS', '514': 'Air Arabia', '603': 'SriLankan', '607': 'Etihad', '618': 'Singapore Airlines', '695': 'EVA Air', '784': 'China Southern', '910': 'Oman Air', '932': 'Virgin Atlantic', '988': 'Asiana', '999': 'Air China' };

const line1 = t => String(t || '').split('\n')[0].trim();
/** The master air waybill number out of "176-1234 5675 DT 12/01/2027", or null */
export function awb(text) {
  const m = /(?:^|\D)(\d{3})[\s-]*(\d{4})\s?(\d{4})(?!\d)/.exec(line1(text)); if (!m) return null;
  const n = m[2] + m[3]; return { no: `${m[1]}-${n}`, airline: AWB[m[1]] || '', wrong: +n.slice(0, 7) % 7 !== +n[7] };
}
/** "MV MAERSK ESSEX V.123W" -> "MAERSK ESSEX": the ship's name without its voyage */
export function shipName(text) {
  let t = line1(text).toUpperCase().replace(/^M\.?\s?[VS]\.?\s+/, '').split(/\s*[\/,(]|\s+V(?:OY)?(?:AGE)?\s*[.:\-]?\s*(?=[A-Z]{0,2}\d)|\s+-\s+/)[0].trim();
  const w = t.split(/\s+/); if (w.length > 2 && /\d/.test(w[w.length - 1]) || w.length === 2 && /^\d+[A-Z]+$|^[A-Z]+\d+[A-Z]+$/.test(w[1])) w.pop();
  return w.join(' ');
}
/** "EK 545 / 12 JAN" -> "EK545" */
export function flightNo(text) { const m = /(?:^|[^A-Z0-9])([A-Z]{2}|[A-Z]\d|\d[A-Z])[\s-]?(\d{2,4})(?![\dA-Z])/.exec(line1(text).toUpperCase()); return m ? m[1] + +m[2] : ''; }

const link = (label, url, copy, hint) => ({ label, url, copy, hint });
/** Everything that can be looked up for a shipment, the best first. */
export function trackers(j) {
  const out = [];
  if (j.type.startsWith('air')) {
    const a = awb(j.mawb_no_date), f = flightNo(j.vessel_voyage);
    if (a) out.push(link(a.no, 'https://www.track-trace.com/aircargo', a.no, a.wrong ? 'The last digit does not match. Is a digit mistyped?' : a.airline || 'Air waybill'));
    if (f) out.push(link('Flight ' + f, 'https://www.flightradar24.com/data/flights/' + f.toLowerCase(), '', 'Live map and past flights'));
    return out;
  }
  const bl = line1(j.mbl_no).split(/\s+(?:DT|DATED?)\b|\s{2,}|,/i)[0].replace(/\s/g, '').toUpperCase(), boxes = (j.containers || []).map(c => String(c.container_no || '').toUpperCase().replace(/[^A-Z0-9]/g, '')).filter(Boolean);
  // The line written on the shipment counts first: many containers are hired, so their letters can name another owner.
  const by = LINES.find(l => l.re.test(j.carrier || '')) || LINES.find(l => l.bl.some(p => bl.startsWith(p))) || LINES.find(l => boxes.some(b => l.box.includes(b.slice(0, 4))));
  for (const b of [...new Set(boxes)]) out.push(by ? link(b, by.url(b), b, by.name) : link(b, 'https://www.track-trace.com/container', b, 'Finds the shipping line by itself'));
  if (bl) out.push(link('BL ' + bl, 'https://www.track-trace.com/bol', bl, by ? by.name : 'Choose the shipping line there'));
  const s = shipName(j.vessel_voyage); if (s) out.push(link(s, 'https://www.vesselfinder.com/vessels?name=' + encodeURIComponent(s).replace(/%20/g, '+'), '', 'Ship on the live map'));
  return out;
}
/** A second page for the same number, for when the first one is down or has changed. */
export const otherWay = t => !t.copy || t.url.includes('track-trace.com') ? null : 'https://www.track-trace.com/container';

// Airports the office is likely to need. Google Flights takes the code; anything else is searched by its name.
export const AIRPORTS = 'Chennai MAA|Bengaluru BLR|Hyderabad HYD|Mumbai BOM|Delhi DEL|Kolkata CCU|Kochi COK|Coimbatore CJB|Tiruchirappalli TRZ|Ahmedabad AMD|Dubai DXB|Abu Dhabi AUH|Sharjah SHJ|Doha DOH|Muscat MCT|Kuwait KWI|Bahrain BAH|Riyadh RUH|Jeddah JED|Dammam DMM|Colombo CMB|Dhaka DAC|Kathmandu KTM|Singapore SIN|Kuala Lumpur KUL|Bangkok BKK|Jakarta CGK|Ho Chi Minh City SGN|Hanoi HAN|Manila MNL|Hong Kong HKG|Shanghai PVG|Guangzhou CAN|Shenzhen SZX|Beijing PEK|Taipei TPE|Seoul ICN|Tokyo NRT|Osaka KIX|Sydney SYD|Melbourne MEL|Auckland AKL|Istanbul IST|Frankfurt FRA|Munich MUC|Hamburg HAM|Paris CDG|Amsterdam AMS|Brussels BRU|Luxembourg LUX|Zurich ZRH|Vienna VIE|Milan MXP|Rome FCO|Madrid MAD|Barcelona BCN|Lisbon LIS|London LHR|Manchester MAN|Dublin DUB|Copenhagen CPH|Stockholm ARN|Oslo OSL|Helsinki HEL|Warsaw WAW|Prague PRG|Budapest BUD|Athens ATH|New York JFK|Chicago ORD|Los Angeles LAX|San Francisco SFO|Atlanta ATL|Dallas DFW|Houston IAH|Miami MIA|Toronto YYZ|Vancouver YVR|Montreal YUL|Mexico City MEX|Sao Paulo GRU|Johannesburg JNB|Nairobi NBO|Addis Ababa ADD|Cairo CAI|Lagos LOS'.split('|').map(t => ({ name: t.slice(0, -4), code: t.slice(-3) }));
export const PORTS = 'Chennai|Kattupalli|Ennore|Tuticorin|Cochin|Nhava Sheva|Mundra|Pipavav|Visakhapatnam|Krishnapatnam|Kolkata|Haldia|Colombo|Chittagong|Jebel Ali|Abu Dhabi|Dammam|Jeddah|Hamad|Sohar|Shuwaikh|Singapore|Port Klang|Tanjung Pelepas|Laem Chabang|Jakarta|Surabaya|Ho Chi Minh City|Haiphong|Manila|Hong Kong|Shanghai|Ningbo|Shenzhen|Qingdao|Xiamen|Tianjin|Kaohsiung|Busan|Tokyo|Yokohama|Kobe|Sydney|Melbourne|Brisbane|Auckland|Istanbul|Piraeus|Genoa|La Spezia|Barcelona|Valencia|Algeciras|Le Havre|Antwerp|Rotterdam|Hamburg|Bremerhaven|Felixstowe|Southampton|London Gateway|Gdansk|Gothenburg|Aarhus|New York|Norfolk|Savannah|Charleston|Houston|Miami|Los Angeles|Long Beach|Oakland|Seattle|Vancouver|Montreal|Halifax|Toronto|Manzanillo|Santos|Durban|Cape Town|Mombasa|Dar es Salaam|Tema|Lagos|Alexandria|Port Said'.split('|');
const plain = t => String(t || '').split(/[\/,\n]/)[0].replace(/\(.*?\)/g, ' ').replace(/\s+/g, ' ').trim();
export function airport(text) {
  const c = /\(([A-Za-z]{3})\)/.exec(text || '') || /^\s*([A-Z]{3})\s*$/.exec(text || ''); if (c) return c[1].toUpperCase();
  const n = plain(text).toLowerCase(), a = AIRPORTS.find(a => a.name.toLowerCase() === n); return a ? a.code : plain(text);
}
/** Free pages that show who goes from one place to another. */
export function planners(mode, from, to, date) {
  if (mode === 'air') {
    const a = airport(from), b = airport(to), codes = /^[A-Z]{3}$/.test(a) && /^[A-Z]{3}$/.test(b);
    return [link('Google Flights', 'https://www.google.com/travel/flights?q=' + encodeURIComponent(`Flights to ${b} from ${a} on ${date} oneway`), '', 'Every passenger flight on that day, most of which carry cargo'),
      codes && link('FlightConnections', `https://www.flightconnections.com/flights-from-${a.toLowerCase()}-to-${b.toLowerCase()}`, '', 'Airlines that fly this route, and on which days')].filter(Boolean);
  }
  const route = `${plain(from)} to ${plain(to)}`;
  return [link('SeaRates', 'https://www.searates.com/schedules/', '', 'Many shipping lines at once'), link('Linescape', 'https://www.linescape.com/', '', 'Many shipping lines at once'), ...LINES.filter(l => l.plan).map(l => link(l.name, l.plan, '', 'Only ' + l.name))].map(l => ({ ...l, route }));
}
const MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split(' ');
/** A date as shipping lines write it (12-Jan-2027, 12/01/27, Tue 12 Jan, 2027-01-12 17:00) as 2027-01-12[T17:00]. Day comes before month. '' when it cannot be read. */
export function readDate(text, now = new Date()) {
  const t = String(text || '').trim().replace(/^(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*[ ,.]+/i, ''); let m, y, mo, d;
  const clock = /[T ,]+(\d{1,2}):(\d\d)(?::\d\d)?$/.exec(t), at = clock && +clock[1] < 24 && +clock[2] < 60 ? `T${clock[1].padStart(2, '0')}:${clock[2]}` : '', s = clock ? t.slice(0, clock.index) : t;
  if ((m = /^(\d{4})[-\/.](\d{1,2})[-\/.](\d{1,2})$/.exec(s))) [, y, mo, d] = m.map(Number);
  else if ((m = /^(\d{1,2})[-\/.](\d{1,2})[-\/.](\d{4}|\d\d)$/.exec(s))) [, d, mo, y] = m.map(Number);
  else if ((m = /^(\d{1,2})(?:st|nd|rd|th)?[-\/. ]*([A-Za-z]{3})[a-z]*[-\/., ]*(\d{4}|\d\d)?$/.exec(s))) { d = +m[1]; mo = MONTHS.indexOf(m[2].toLowerCase()) + 1; y = m[3] ? +m[3] : 0; }
  else if ((m = /^([A-Za-z]{3})[a-z]*[. ]+(\d{1,2})(?:st|nd|rd|th)?(?:[, ]+(\d{4}))?$/.exec(s))) { d = +m[2]; mo = MONTHS.indexOf(m[1].toLowerCase()) + 1; y = m[3] ? +m[3] : 0; }
  else return '';
  if (y && y < 100) y += 2000;
  if (!y) { y = now.getFullYear(); if (new Date(y, mo - 1, d) < new Date(now - 120 * 864e5)) y++; }  // no year: the coming one, or a sailing of the last months
  const x = new Date(y, mo - 1, d); if (!mo || x.getMonth() !== mo - 1 || x.getDate() !== d) return '';
  return `${y}-${String(mo).padStart(2, '0')}-${String(d).padStart(2, '0')}${at}`;
}
export const daysBetween = (a, b) => { const p = t => { const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(t || ''); return m && Date.UTC(m[1], m[2] - 1, m[3]); }, x = p(a), y = p(b); return x && y ? Math.round((y - x) / 864e5) : null; };
