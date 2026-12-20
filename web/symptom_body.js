// Hình người để chọn vị trí: cả người (trước/sau), khuôn mặt phóng to và bụng chia 9 vùng.
// Đường viền cơ thể và tóc lấy từ react-native-body-highlighter (MIT, xem symptom_shape.js); phần còn lại vẽ riêng.
import shape from './symptom_shape.js';

const MIRROR = 'translate(724 0) scale(-1 1)';
// Vùng bên trái màn hình; bên phải là ảnh gương. Toạ độ theo hình gốc 724 × 1448.
const LIMBS = {
  shoulder: 'M324 262V302L256 318 247 360 243 412H140V262Z',
  arm: 'M140 412H243L252 446 224 486 140 466Z',
  elbow: 'M140 466 224 486 226 556 110 536Z',
  forearm: 'M110 536 226 556 176 694 84 672Z',
  hand: 'M84 672 176 694V830H20V672Z',
  thigh: 'M200 640H224L246 672 340 766H362V906H200Z',
  knee: 'M200 906H362V1006H200Z',
  shin: 'M200 1006H362V1236H200Z',
  foot: 'M200 1236H362V1360H200Z',
};
const BODY = {
  front: {
    head: 'M280 80H444V246Q362 272 280 246Z',
    throat: 'M300 240Q362 274 424 240V302H300Z',
    chest: 'M324 302H400L468 318 477 360 481 412 473 448Q362 470 251 448L243 412 247 360 256 318Z',
    abdomen: 'M251 448Q362 470 473 448L505 640H219Z',
    private: 'M219 640H505L478 672 384 766H340L246 672Z',
  },
  back: {
    head: 'M280 80H444V232H280Z',
    nape: 'M300 232H424V302H300Z',
    'back-upper': 'M324 302H400L468 318 477 360 481 412 473 448 464 490H260L251 448 243 412 247 360 256 318Z',
    'back-lower': 'M260 490H464L502 628H222Z',
    buttocks: 'M222 628H502V780H222Z',
  },
};
// Chữ chỉ dẫn hai bên hình: [vùng, chữ, điểm nối trên thân, dòng chữ]. Cũng bấm được, nên vùng nhỏ vẫn dễ chọn.
const LABELS = {
  front: {
    left: [['shoulder', 'Vai', 205, 345], ['arm', 'Cánh tay', 195, 435], ['elbow', 'Khuỷu tay', 165, 512], ['forearm', 'Cẳng tay', 140, 605], ['hand', 'Bàn tay', 70, 760],
      ['thigh', 'Đùi', 250, 850], ['knee', 'Đầu gối', 262, 955], ['shin', 'Cẳng chân', 255, 1110], ['foot', 'Bàn chân', 250, 1300]],
    right: [['head', 'Đầu, mặt', 415, 160], ['throat', 'Cổ họng', 395, 272], ['chest', 'Ngực', 440, 385], ['abdomen', 'Bụng', 440, 560], ['private', 'Vùng kín', 420, 690]],
  },
  back: {
    left: [['shoulder', 'Vai', 205, 345], ['arm', 'Cánh tay', 195, 435], ['elbow', 'Khuỷu tay', 165, 512], ['forearm', 'Cẳng tay', 140, 605], ['hand', 'Bàn tay', 70, 760],
      ['thigh', 'Đùi', 250, 850], ['knee', 'Đầu gối', 262, 955], ['shin', 'Cẳng chân', 255, 1110], ['foot', 'Bàn chân', 250, 1300]],
    right: [['head', 'Đầu', 415, 160], ['nape', 'Gáy', 395, 268], ['back-upper', 'Lưng trên', 440, 385], ['back-lower', 'Thắt lưng', 440, 560], ['buttocks', 'Mông', 440, 690]],
  },
};

// Một vùng bấm được. part: bên phải/trái của người bệnh, hoặc ô trên bụng.
function zone(region, part, d, sel, name, transform = '') {
  const on = sel.region === region && (!part || sel.part === part || sel.part === 'both' || sel.part === 'all');
  return `<path class="zone ${on ? 'selected' : ''}" d="${d}" ${transform ? `transform="${transform}"` : ''} role="button" tabindex="0" aria-label="${name}" aria-pressed="${on}" data-region="${region}" ${part ? `data-part="${part}"` : ''}><title>${name}</title></path>`;
}
function label([region, text, x, y], side, sel, edge, far) {
  const left = side === 'left', on = sel.region === region;
  return `<g class="tag ${on ? 'selected' : ''}" data-region="${region}" aria-hidden="true"><path d="M${x} ${y}H${edge}"/><circle cx="${x}" cy="${y}" r="7"/>
    <rect x="${left ? far : edge}" y="${y - 42}" width="${Math.abs(far - edge)}" height="84"/><text x="${left ? edge - 12 : edge + 12}" y="${y + 14}" text-anchor="${left ? 'end' : 'start'}">${text}</text></g>`;
}
function person(view) {
  const front = view === 'front', shift = front ? '' : 'transform="translate(-724 0)"';
  return `<defs><clipPath id="clip-body"><path d="${shape[view].outline}" ${shift}/></clipPath></defs>
    <path d="${shape[view].outline}" ${shift} class="skin"/>
    ${front ? '<path class="skin" d="M312 190V150Q316 118 362 118T412 150V190Z"/>' : ''}
    <path d="${shape[view].hair}" ${shift} class="hair"/>
    ${front ? `<g class="features"><path d="M330 158q10-6 20 0M374 158q10-6 20 0" /><circle cx="340" cy="171" r="4.5"/><circle cx="384" cy="171" r="4.5"/><path d="M362 174l-5 22h9M346 215q16 10 32 0"/></g>` : ''}
    <g clip-path="url(#clip-body)"><path class="shirt" d="${front ? 'M312 280Q362 352 412 280' : 'M306 286Q362 312 418 286'}L600 260V436L478 452 520 655H204L246 452 130 436V260Z"/>
      <path class="pants" d="M190 640H534V862H378L362 760 346 862H190Z"/><path class="fold" d="${front ? 'M362 660V752' : 'M362 655V752'}"/></g>
    <path d="${shape[view].outline}" ${shift} class="outline"/>`;
}

export function body(view, sel, names) {
  const front = view === 'front', L = front ? 'right' : 'left', R = front ? 'left' : 'right';
  const zones = Object.entries(BODY[view]).map(([id, d]) => zone(id, '', d, sel, names(id)))
    .concat(Object.entries(LIMBS).flatMap(([id, d]) => {
      if (id === 'thigh' && !front) d = 'M200 780H362V906H200Z';
      return [zone(id, L, d, sel, names(id, L)), zone(id, R, d, sel, names(id, R), MIRROR)];
    })).join('');
  return `<svg class="body-svg" viewBox="-206 78 1136 1290" aria-label="Cơ thể nhìn từ ${front ? 'trước' : 'sau'}">
    ${person(view)}<g clip-path="url(#clip-body)">${zones}</g>
    ${LABELS[view].left.map(t => label(t, 'left', sel, 18, -206)).join('')}${LABELS[view].right.map(t => label(t, 'right', sel, 706, 930)).join('')}
    <text class="side" x="-200" y="106">${front ? 'BÊN PHẢI' : 'BÊN TRÁI'}</text><text class="side" x="924" y="106" text-anchor="end">${front ? 'BÊN TRÁI' : 'BÊN PHẢI'}</text></svg>`;
}

export function face(sel, names) {
  const ellipse = (cx, cy, rx, ry) => `M${cx - rx} ${cy}a${rx} ${ry} 0 1 0 ${2 * rx} 0a${rx} ${ry} 0 1 0 ${-2 * rx} 0Z`;
  const eye = x => `<path class="white" d="M${x - 44} 300Q${x} 262 ${x + 44} 300Q${x} 330 ${x - 44} 300Z"/><circle cx="${x}" cy="297" r="17" class="iris"/><circle cx="${x}" cy="297" r="8" class="pupil"/><circle cx="${x + 6}" cy="291" r="4" class="white"/>
    <path class="line thick" d="M${x - 46} 301Q${x} 258 ${x + 46} 301"/><path class="brow" d="M${x - 50} 250Q${x} 222 ${x + 50} 246"/>`;
  const tag = (region, text, x, y, side) => label([region, text, x, y], side, sel, side === 'left' ? 22 : 578, side === 'left' ? -206 : 806);
  return `<svg class="body-svg face-svg" viewBox="-206 30 1012 620" aria-label="Khuôn mặt">
    <path class="skin" d="M232 470V575Q232 600 150 622L90 650H510L450 622Q368 600 368 575V470Z"/><path class="shirt" d="M60 650Q120 618 196 606Q300 690 404 606Q480 618 540 650Z"/>
    <path class="skin edge" d="${ellipse(128, 318, 32, 54)}${ellipse(472, 318, 32, 54)}"/><path class="line" d="M116 300q16-16 22 6t-12 34M484 300q-16-16-22 6t12 34"/>
    <path class="skin edge" d="M142 230C142 120 458 120 458 230V345C458 450 372 532 300 532S142 450 142 345Z"/>
    <path class="hair" d="M134 290C96 120 190 52 300 52S504 120 466 290L452 290C452 230 432 196 396 176C340 206 240 204 190 184C162 204 148 236 148 290Z"/>
    ${eye(220)}${eye(380)}<path class="line thick" d="M300 300Q288 350 274 376Q272 396 296 394M326 378Q330 394 304 394"/>
    <path class="lip" d="M236 448Q272 426 300 438Q328 426 364 448Q300 462 236 448Z"/><path class="white" d="M248 449Q300 460 352 449Q300 472 248 449Z"/><path class="lip" d="M242 450Q300 506 358 450Q300 476 242 450Z"/>
    ${zone('throat', '', 'M232 522Q300 548 368 522V640H232Z', sel, names('throat'))}
    ${zone('face', '', 'M142 238H458V345C458 450 372 532 300 532S142 450 142 345Z', sel, names('face'))}
    ${zone('head', '', 'M128 238C120 110 200 48 300 48S480 110 472 238Z', sel, names('head'))}
    ${zone('ear', 'right', ellipse(124, 318, 38, 62), sel, names('ear', 'right'))}${zone('ear', 'left', ellipse(476, 318, 38, 62), sel, names('ear', 'left'))}
    ${zone('eye', 'right', ellipse(218, 298, 58, 40), sel, names('eye', 'right'))}${zone('eye', 'left', ellipse(382, 298, 58, 40), sel, names('eye', 'left'))}
    ${zone('nose', '', 'M282 296H318L344 388Q340 408 300 410T256 388Z', sel, names('nose'))}${zone('mouth', '', ellipse(300, 458, 84, 42), sel, names('mouth'))}
    ${tag('head', 'Đầu', 170, 120, 'left')}${tag('ear', 'Tai', 112, 318, 'left')}${tag('face', 'Mặt, má', 186, 430, 'left')}${tag('throat', 'Cổ họng', 250, 580, 'left')}
    ${tag('eye', 'Mắt', 400, 238, 'right')}${tag('nose', 'Mũi', 322, 352, 'right')}${tag('mouth', 'Miệng, răng', 360, 470, 'right')}
    <text class="side" x="-200" y="62">BÊN PHẢI</text><text class="side" x="800" y="62" text-anchor="end">BÊN TRÁI</text></svg>`;
}

export function belly(sel, names) {
  const x = [236, 322, 402, 488], y = [444, 516, 584, 662];
  const cells = [['upper-right', 'Trên', 'phải'], ['upper', 'Trên', 'rốn'], ['upper-left', 'Trên', 'trái'], ['side-right', 'Hông', 'phải'], ['navel', 'Quanh', 'rốn'], ['side-left', 'Hông', 'trái'],
    ['lower-right', 'Dưới', 'phải'], ['lower', 'Dưới', 'rốn'], ['lower-left', 'Dưới', 'trái']];
  return `<svg class="body-svg belly-svg" viewBox="196 396 332 300" aria-label="Vùng bụng"><defs><clipPath id="clip-body"><path d="${shape.front.outline}"/></clipPath></defs>
    <path class="skin" d="${shape.front.outline}"/><g clip-path="url(#clip-body)"><path class="shirt" d="M130 260H600V440Q362 462 130 440Z"/><path class="pants" d="M190 664Q362 684 534 664V862H190Z"/></g>
    <g clip-path="url(#clip-body)">${cells.map(([id], i) => zone('abdomen', id, `M${x[i % 3]} ${y[i / 3 | 0]}H${x[i % 3 + 1]}V${y[(i / 3 | 0) + 1]}H${x[i % 3]}Z`, sel, names('abdomen', id))).join('')}</g>
    <ellipse class="navel" cx="362" cy="530" rx="4" ry="6"/><path d="${shape.front.outline}" class="outline"/>
    ${cells.map(([id, a, b], i) => { const cx = [289, 362, 435][i % 3], cy = y[i / 3 | 0] + 34 + (id === 'navel' ? 10 : 0); return `<text class="cell ${sel.part === id || sel.part === 'all' ? 'selected' : ''}" x="${cx}" y="${cy}">${a}<tspan x="${cx}" dy="17">${b}</tspan></text>`; }).join('')}
    <text class="side" x="200" y="412">PHẢI</text><text class="side" x="524" y="412" text-anchor="end">TRÁI</text></svg>`;
}

// Dấu nhỏ ở góc biểu tượng: nói triệu chứng là gì (đau, sưng, ngứa, chảy máu…).
const MARKS = {
  pain: ['#c62f22', 'M13 2 5 13h5l-2 9 9-12h-5z'], hit: ['#c62f22', 'M12 1l2.6 6L21 4l-3 6 5 3-6 1 1 7-6-4-6 4 1-7-6-1 5-3-3-6 6.400 3z'],
  blood: ['#c62f22', 'M12 2C8 8 5 11 5 15a7 7 0 0 0 14 0c0-4-3-7-7-13z'], water: ['#1f78c1', 'M12 2C8 8 5 11 5 15a7 7 0 0 0 14 0c0-4-3-7-7-13z'], pus: ['#b58a00', 'M12 2C8 8 5 11 5 15a7 7 0 0 0 14 0c0-4-3-7-7-13z'],
  burn: ['#d9600a', 'M13 1c1 5 6 7 6 13a7 7 0 0 1-14 0c0-3 2-4 3-7 1 1 2 2 2 4 3-3 3-6 3-10z'], hot: ['#c62f22', 'M10 3a2 2 0 0 1 4 0v10a5 5 0 1 1-4 0z'],
  lump: ['#8a4fa8', 'M3 19h18v2H3zM5 18a7 7 0 0 1 14 0z'], dust: ['#6b5a48', 'M5 5h5v5H5zM14 8l6 2-3 5-5-2zM6 14l6 1-2 6-6-2z'], weak: ['#4a6572', 'M9 2h6v11h5l-8 9-8-9h5z'],
};
const LINES = {
  swell: ['#d9600a', 'M12 8V2M9 5l3-3 3 3M12 16v6M9 19l3 3 3-3M8 12H2M5 9l-3 3 3 3M16 12h6M19 9l3 3-3 3'], itch: ['#d9600a', 'M4 18 10 4M9 20 15 6M14 21 20 8'],
  numb: ['#4a6572', 'M2 8l4-4 4 4 4-4 4 4 4-4M2 15l4-4 4 4 4-4 4 4 4-4M2 22l4-4 4 4 4-4 4 4 4-4'], stiff: ['#4a6572', 'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4'],
  spin: ['#8a4fa8', 'M12 12a2 2 0 1 1 2 2 5 5 0 1 1 3-5 8 8 0 1 1-8-6'], wave: ['#4a6572', 'M3 6q4-5 8 0t10 0M3 13q4-5 8 0t10 0M3 20q4-5 8 0t10 0'], no: ['#c62f22', 'M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18M6 6l12 12'],
  ask: ['#4a6572', 'M8 8a4 4 0 1 1 6 3.500c-2 1-2 2-2 4M12 20v.500'], cramp: ['#c62f22', 'M3 12h4l2-7 4 15 3-11 2 3h3'], red: ['#c62f22', 'M12 6v12M6 12h12M8 8l8 8M16 8l-8 8'],
  rash: ['#c62f22', 'M6 6h.010M13 4h.010M19 8h.010M9 12h.010M16 14h.010M5 17h.010M12 20h.010M19 20h.010'],
};
export function mark(name) {
  const line = LINES[name], [color, d] = line || MARKS[name] || [];
  if (!d) return '';
  return `<svg class="mark" viewBox="-5 -5 34 34" aria-hidden="true"><circle cx="12" cy="12" r="16.500" fill="#fff" stroke="${color}" stroke-width="1.500"/><path d="${d}" ${line ? `fill="none" stroke="${color}" stroke-width="${name === 'rash' ? 5 : 2.600}" stroke-linecap="round" stroke-linejoin="round"` : `fill="${color}"`}/></svg>`;
}
