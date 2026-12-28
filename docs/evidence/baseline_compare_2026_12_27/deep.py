"""python deep.py BiLSTM RAW S01 | python deep.py LSTM A6 S01 -- cùng công thức fit() vòng 6."""
import sys, json
from common import *
import numpy as np, torch
sys.path[:0] = [str(HERE.parents[3] / 'AI_edge/vsl'), str(HERE.parents[3] / 'AI_edge')]
import k12_v11_demo as old
from model import VSLBiLSTM
from build_tensors import CLASSES, LABEL, OUT as TENS
class LSTM1(torch.nn.Module):
    def __init__(s, d, c): super().__init__(); s.l = torch.nn.LSTM(d, 128, batch_first=True); s.o = torch.nn.Linear(128, c)
    def forward(s, x): return s.o(s.l(x)[0][:, -1])
def make(kind, inp):
    d = {'RAW': 126, 'A6': 317}[inp]
    return VSLBiLSTM(input_size=d, num_classes=17) if kind == 'BiLSTM' else LSTM1(d, 17)
if __name__ == '__main__':
    kind, inp, fold = sys.argv[1:]; torch.set_num_threads(1)
    dest = WORK / f'deep__{kind}__{inp}__{fold}.pt'
    if dest.exists(): sys.exit()
    with np.load(TENS / (fold + '.npz')) as d:
        ok = d['valid']; y = d['y'][ok]
        x = np.load(WORK / f'raw__{fold}.npy')[ok] if inp == 'RAW' else d['X'][ok]
    x = np.ascontiguousarray(x, np.float32); k = old.v.k
    k.CLASSES, k.LABEL, old.v.v2.U = list(CLASSES), dict(LABEL), LABEL['UNKNOWN']
    if kind == 'BiLSTM':
        k.new_model = lambda: make(kind, inp); old.v.OUT = old.base.OUT = WORK; old.base.CURRENT_JOB = (kind + inp, 41, fold)
        state, acc = old.base.fit(x, y, 41, epochs=40)
    else:
        torch.manual_seed(41); np.random.seed(41); m = make(kind, inp); n = np.bincount(y, minlength=17)
        w = len(y) / (17 * n); w[16] *= 12
        loss = torch.nn.CrossEntropyLoss(weight=torch.tensor(w, dtype=torch.float32)); opt = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=1e-4)
        xt, yt = torch.from_numpy(x), torch.from_numpy(y.astype(np.int64))
        for ep in range(40):
            for g in opt.param_groups: g['lr'] = old.v.stable.learning_rate(ep, 40)
            for ix in torch.randperm(len(xt)).split(k.BATCH): opt.zero_grad(set_to_none=True); loss(m(xt[ix]), yt[ix]).backward(); opt.step()
        m.eval(); state = m.state_dict()
        with torch.no_grad(): acc = float((torch.cat([m(b) for b in xt.split(512)]).argmax(1) == yt).float().mean())
    torch.save({'state': state, 'train_acc': acc}, dest); print(kind, inp, fold, 'train_acc', acc, flush=True)
