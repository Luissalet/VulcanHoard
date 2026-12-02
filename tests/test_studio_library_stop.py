import threading

from vulcan.folder_listings import DraftWorker
from vulcan import watcher as watcher_module


def test_draft_stop_keeps_completed_work_and_does_not_start_the_next_target():
    entered,release,finished=threading.Event(),threading.Event(),threading.Event()
    targets=[]
    class Store:
        def draft_one(self,root_id,rel,link,overwrite):
            targets.append((root_id,rel))
            entered.set()
            release.wait()
            return {'ok':True}
    worker=DraftWorker(Store(),lambda:None)
    worker.start([(1,'first'),(1,'second')],False)
    assert entered.wait(2)
    stopper=threading.Thread(target=lambda:(worker.stop(),finished.set()))
    stopper.start()
    try:
        assert worker._stop.wait(2)
        assert not finished.is_set()
        release.set()
        stopper.join(2)
        assert finished.is_set() and not worker.running()
        assert targets==[(1,'first')]
        assert worker.status()['done']==1 and worker.status()['phase']=='cancelled'
    finally:
        release.set()
        stopper.join()


def test_watcher_stop_joins_a_callback_already_removed_from_pending_timers(monkeypatch):
    entered,release,joined=threading.Event(),threading.Event(),threading.Event()
    monkeypatch.setattr(watcher_module,'DEBOUNCE_S',0)
    def enqueue(identity):
        entered.set()
        release.wait()
    watcher=watcher_module.Watcher(enqueue)
    watcher._bump(1)
    assert entered.wait(2)
    with watcher._lock:
        timer=next(iter(watcher._timer_threads))
        assert not watcher._timers
    original_join=timer.join
    def join(*args,**kwargs):
        joined.set()
        return original_join(*args,**kwargs)
    monkeypatch.setattr(timer,'join',join)
    stopper=threading.Thread(target=watcher.stop)
    stopper.start()
    try:
        assert joined.wait(2)
        assert stopper.is_alive()
        release.set()
        stopper.join(2)
        assert not stopper.is_alive() and not timer.is_alive()
        assert not watcher._timer_threads
    finally:
        release.set()
        stopper.join()


def test_draft_setup_failure_finishes_batch_and_can_retry(monkeypatch):
    uncaught = []
    monkeypatch.setattr(threading, 'excepthook', uncaught.append)

    def broken_link():
        raise RuntimeError('Synthetic initialization failure')

    worker = DraftWorker(None, broken_link)
    worker.start([(1, 'draft')], False)
    assert worker.wait_idle(5)
    result = worker.status()
    assert result['phase'] == 'error' and result['finished_at'] is not None
    assert result['done'] == 0
    assert result['errors'] == [{'error': 'Synthetic initialization failure'}]
    assert not uncaught

    class Store:
        def draft_one(self, root_id, rel, link, overwrite):
            return {'ok': True}

    worker.folder_listings = Store()
    worker.link_factory = lambda: None
    worker.start([(1, 'draft')], False)
    assert worker.wait_idle(5)
    result = worker.status()
    assert result['phase'] == 'done' and result['drafted'] == 1 and not result['errors']


def test_watcher_can_unwatch_during_event_dispatch():
    observer_lock = threading.Lock()
    dispatch_has_lock = threading.Event()
    unschedule_entered = threading.Event()
    unscheduled = []

    class Observer:
        def unschedule(self, watch):
            unschedule_entered.set()
            if not observer_lock.acquire(timeout=2):
                return
            try:
                unscheduled.append(watch)
            finally:
                observer_lock.release()

        def stop(self):
            pass

        def join(self):
            pass

    watcher = watcher_module.Watcher(lambda root_id: True)
    watch = object()
    watcher._observer = Observer()
    watcher._watches[1] = watch

    def dispatch():
        # Watchdog dispatches handlers while holding the same lock as unschedule().
        with observer_lock:
            dispatch_has_lock.set()
            if unschedule_entered.wait(5):
                watcher._bump(1)

    dispatcher = threading.Thread(target=dispatch)
    dispatcher.start()
    try:
        assert dispatch_has_lock.wait(5)
        watcher.sync([])
        dispatcher.join(5)
        assert not dispatcher.is_alive()
        assert unscheduled == [watch]
        assert not watcher._timers
    finally:
        dispatcher.join(5)
        watcher.stop()
