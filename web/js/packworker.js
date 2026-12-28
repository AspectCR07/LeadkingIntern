import { pack } from './packing.js';
onmessage = e => postMessage({ id: e.data.id, plan: pack(e.data.container, e.data.items) });
