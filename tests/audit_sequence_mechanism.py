"""Read-only logic audit: synthetic landmarks/class outputs, real sequence code.

No camera, robot, model, Gemini or TTS network requests. Does not change thresholds.
Run: .venv/Scripts/python.exe -m tests.audit_sequence_mechanism
"""
import hashlib
import json
import time
from pathlib import Path
import numpy as np

from server.language.composer import PhraseComposer
from server.recognition.hub import Hub
from server.recognition.recognizer import Recognizer
from tests.helpers import ScriptedClassifier, ScriptedTracker, sign_frames
from tests.test_language import Job, Writer, word

ROOT=Path(__file__).resolve().parents[1]


class Words(ScriptedClassifier):
    composes=True
    texts={'K01':'TOI','K02':'HELP','K10':'PAIN'}


class RigidHand(ScriptedTracker):
    """Noncollapsed fixed hand layout; translate x/y while depth stays fixed."""
    def track(self,jpeg,timestamp_ms):
        pos=float(jpeg);x=np.zeros(126,np.float32)
        x[:63]=np.array([[pos+(i%5)*.005,pos+(i//5)*.005,-i*.0001] for i in range(21)],np.float32).ravel()
        return x


def fps_sweep():
    records=[]
    for dt in (25,33,50,66,100,140):
        model=ScriptedClassifier('G01');rec=Recognizer(RigidHand(),model);out=[]
        for at in range(0,1901,dt):
            pos=.2 if at<=300 else .2+.2*min((at-300)/1000,1.)
            result=rec.process(('%.7f'%pos).encode(),at)
            if result:out.append(result.kind)
        records.append(dict(step_ms=dt,nominal_fps=1000/dt,physical_path='fixed hand layout; rest300ms; xy translation .2 units/s for1s, unchanged z; hold600ms',
                            inferences=model.calls,outcomes=out,final_phase=rec.phase))
    return records


def interrupted_phrase(kind):
    writer=Writer(Job('STUB_JOINED'));composer=PhraseComposer(writer,pause_s=2.)
    labels=('K01','UNKNOWN','K10') if kind=='unknown_between' else ('K01','K02','K10')
    classifier=Words(*labels);hub=Hub(classifier,ScriptedTracker,composer_factory=lambda:composer)
    sid=hub.open_session('audit');rec=Recognizer(ScriptedTracker(),classifier,composer.interrupt)
    frames=sign_frames(1000)+sign_frames(2540)
    if kind=='unknown_between':frames+=sign_frames(4080)
    else:
        head=sign_frames(4080)[:7];frames+=head+[(head[-1][0]+140*(i+1),b'none') for i in range(8)]
    outcomes=[]
    for at,jpeg in frames:
        result=rec.process(jpeg,at)
        if result:outcomes.append(dict(kind=result.kind,label=result.label))
        hub._publish(hub._session,rec,result,composer)
    phase=rec.phase
    sentences=composer.tick(time.monotonic()+3,rec.signing)
    return dict(scenario=kind,outcomes=outcomes,phase_before_phrase_close=phase,
                word_events=[e['text'] for e in hub.poll(sid,0)['events']],
                writer_received=writer.received,sentences=[dict(source=s.source,words=[w.label for w in s.words]) for s in sentences],
                external_network_calls=0,scope='Core replay: classifier/tracker/writer scripted; actual recognizer/segmenter/hub publish/composer')


def late_writer():
    job=Job('LATE_STUB',done=False);composer=PhraseComposer(Writer(job),pause_s=2.,timeout_s=6.)
    composer.add(word('A'),0);composer.add(word('B'),0);assert composer.tick(2,False)==[]
    # Writer returns after deadline8, before the next recognition-loop tick8.5.
    job.done=True
    result=composer.tick(8.5,False)
    return dict(job_deadline=8.,next_tick=8.5,scenario='job becomes done after deadline but before next tick',
                returned=[dict(source=s.source,text=s.text) for s in result],external_network_calls=0)


def client_pending_phrase():
    from yanshee_client.state import AppState
    state=AppState()
    for i in (1,2):state.accept([dict(event_id='s:'+str(i),kind='word',phrase=1,text='P1W'+str(i))])
    before=state.snapshot();state.accept([dict(event_id='s:3',kind='word',phrase=2,text='P2W1')]);after=state.snapshot()
    return dict(before_draft=[r['text'] for r in before['draft']],after_draft=[r['text'] for r in after['draft']],
                after_history=[r['text'] for r in after['history']],scenario='phrase1 still waiting for Gemini when phrase2 starts')


def main():
    source=['server/recognition/landmarks.py','server/recognition/segmenter.py','server/recognition/recognizer.py',
            'server/recognition/hub.py','server/language/composer.py','yanshee_client/state.py']
    before={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in source}
    results=dict(scope='SYNTHETIC_LOGIC_REPLAY_NOT_LIVE_SIGNING',fps=fps_sweep(),
                 rejected_sign=interrupted_phrase('hand_loss_mid_third'),unknown_between=interrupted_phrase('unknown_between'),
                 writer_deadline=late_writer(),pending_client_phrase=client_pending_phrase())
    after={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in source}
    results.update(source_sha256=after,source_stable_during_replay=before==after)
    dest=ROOT/'logs/sequence_audit_2026_11_29';dest.mkdir(exist_ok=True)
    (dest/'logic_replay.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,ensure_ascii=True,indent=2))


if __name__=='__main__':main()
