// The numbers on a shipment, dates as shipping lines write them, and the pages they lead to.
import assert from 'node:assert/strict';
import { awb, shipName, flightNo, trackers, planners, readDate, airport, daysBetween, LINES } from '../web/js/track.js';

assert.deepEqual(awb('176-1234 5675 DT 12/01/2027'), { no: '176-12345675', airline: 'Emirates', wrong: false });
assert.equal(awb('17612345675').no, '176-12345675');
assert.equal(awb('176-12345678').wrong, true);
assert.equal(awb('MAA-1234'), null);
for (const [a, b] of [['MV MAERSK ESSEX V.123W', 'MAERSK ESSEX'], ['EVER GIVEN / 0123W', 'EVER GIVEN'], ['M.V. NEW STAR 104', 'NEW STAR'], ['MSC OSCAR VOY 12A', 'MSC OSCAR'], ['OOCL TOKYO - 045E', 'OOCL TOKYO'], ['HANSA 12W', 'HANSA'], ['X-PRESS ANGLESEY 25001E', 'X-PRESS ANGLESEY'], ['VIENNA EXPRESS', 'VIENNA EXPRESS'], ['', '']]) assert.equal(shipName(a), b, a);
for (const [a, b] of [['EK 545 / 12 JAN', 'EK545'], ['6E-1234', '6E1234'], ['QR0529', 'QR529'], ['EK545/EK043', 'EK545'], ['to be told', '']]) assert.equal(flightNo(a), b, a);

const sea = o => trackers({ type: 'sea_export', containers: [], ...o });
const box = [{ container_no: 'MSKU 123456-5' }, { container_no: 'MSKU1234565' }];
assert.deepEqual(sea({ containers: box }).map(t => [t.label, t.hint, t.copy]), [['MSKU1234565', 'Maersk', 'MSKU1234565']]);
assert.equal(sea({ containers: box, carrier: 'HAPAG LLOYD' })[0].hint, 'Hapag-Lloyd');  // a hired box: the line named on the shipment counts
assert.equal(sea({ containers: [{ container_no: 'XXXU1234567' }], mbl_no: 'ONEYMAA123 DT 01.01.2027' })[0].hint, 'ONE');
assert.match(sea({ containers: [{ container_no: 'XXXU1234567' }] })[0].url, /track-trace/);
assert.equal(sea({ mbl_no: 'ONEYMAA123 DT 01.01.2027' })[0].copy, 'ONEYMAA123');
assert.equal(sea({ carrier: 'SOMEONE ELSE' }).length, 0);
assert.match(sea({ vessel_voyage: 'EVER GIVEN 12W' })[0].url, /name=EVER\+GIVEN$/);
assert.deepEqual(trackers({ type: 'air_export', mawb_no_date: '157-12345675', vessel_voyage: 'QR 529' }).map(t => t.label), ['157-12345675', 'Flight QR529']);
for (const l of LINES) assert.match(l.url("A&B#").replace('A&B#', ''), /^https:\/\/[a-z0-9.-]+\//);
// numbers are cleaned before they reach an address
assert.ok(!sea({ containers: [{ container_no: 'MSKU"><script>&x=1' }] })[0].url.match(/[<>"&]/));

const now = new Date(2026, 11, 28);
for (const [a, b] of [['12-Jan-2027', '2027-01-12'], ['12/01/27', '2027-01-12'], ['12.1.2027', '2027-01-12'], ['Tue 12 Jan', '2027-01-12'], ['Jan 12, 2027', '2027-01-12'], ['20 Dec', '2026-12-20'], ['1st February 2027', '2027-02-01'], ['2027-01-12 17:00', '2027-01-12T17:00'], ['12/01/2027 9:30', '2027-01-12T09:30'], ['2027-01-12T17:00', '2027-01-12T17:00'], ['31/02/2027', ''], ['01/13/2027', ''], ['soon', ''], ['', '']]) assert.equal(readDate(a, now), b, a);
assert.equal(daysBetween('2027-03-27', '2027-03-29'), 2); assert.equal(daysBetween('', '2027-03-29'), null);
assert.equal(airport('Chennai (MAA)'), 'MAA'); assert.equal(airport('CHENNAI / INDIA'), 'MAA'); assert.equal(airport('fra'), 'fra'); assert.equal(airport('Leipzig'), 'Leipzig');
assert.match(decodeURIComponent(planners('air', 'Chennai', 'Frankfurt (FRA)', '2027-01-12')[0].url), /Flights to FRA from MAA on 2027-01-12 oneway/);
assert.equal(planners('air', 'Chennai', 'Leipzig', '2027-01-12').length, 1);
assert.ok(planners('sea', 'Chennai', 'Hamburg', '2027-01-12').length > 4);
console.log('ok');
