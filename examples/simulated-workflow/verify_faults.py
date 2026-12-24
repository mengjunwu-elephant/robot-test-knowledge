import sys, importlib.util, json
from pathlib import Path
d=Path(__file__).resolve().parent
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
fixture=load('sim_fixture',d/'conftest.py');query=load('sim_query',d/'test_get_mode.py');setter=load('sim_setter',d/'test_set_mode.py')
checks=[]
class WrongQuery(fixture.MemoryConfig):
 def get_mode(self):return 'unexpected'
try:query.test_get_mode(WrongQuery(),{'expected':'idle'})
except AssertionError:checks.append('query rejects wrong business value')
else:raise AssertionError('query accepted wrong value')
class WrongReturn(fixture.MemoryConfig):
 def set_mode(self,mode):
  result=super().set_mode(mode)
  return {'accepted':False} if mode=='eco' else result
obj=WrongReturn()
try:setter.test_set_mode(obj,{'mode':'eco','expected_return':{'accepted':True}})
except AssertionError:pass
else:raise AssertionError('setter accepted wrong business response')
assert obj.mode=='idle' and obj.calls[-1]==('get_mode',);checks.append('failed setter assertion still restores and reads original')
class RestoreFailure(fixture.MemoryConfig):
 def set_mode(self,mode):
  if mode=='idle':raise RuntimeError('simulated restore failure')
  return super().set_mode(mode)
obj=RestoreFailure()
try:setter.test_set_mode(obj,{'mode':'eco','expected_return':{'accepted':True}})
except RuntimeError:checks.append('restore failure is observable')
else:raise AssertionError('restore failure hidden')
class BothFailure(RestoreFailure):
 def set_mode(self,mode):
  result=super().set_mode(mode)
  return {'accepted':False} if mode=='eco' else result
try:setter.test_set_mode(BothFailure(),{'mode':'eco','expected_return':{'accepted':True}})
except AssertionError as e:
 assert isinstance(e.__cause__,RuntimeError);checks.append('business failure retains restoration failure as cause')
else:raise AssertionError('original failure lost')
obj=fixture.MemoryConfig();setter.test_set_mode_invalid(obj,{'mode':'invalid'});assert obj.mode=='idle';checks.append('specific exception leaves original state unchanged')

service_query=load('sim_service_query',d/'test_service_get_mode.py')
service_setter=load('sim_service_setter',d/'test_service_set_mode.py')
class WrongServiceQuery(fixture.MemoryService):
 def call(self,service,request,timeout_s):return {'success':True,'data':'wrong'}
try:service_query.test_service_get_mode(WrongServiceQuery(),{'expected':'idle','timeout_s':0.5})
except AssertionError:checks.append('service success alone does not pass wrong business value')
else:raise AssertionError('service accepted wrong business value')
obj=fixture.MemoryService()
try:service_setter.test_service_set_mode(obj,{'parameters':{'mode':'eco'},'expected_return':'wrong','expected_data':'eco','timeout_s':0.5})
except AssertionError:pass
else:raise AssertionError('service accepted wrong return')
assert obj.mode=='idle' and obj.requests[-1][0]=='get_mode'
assert all(set(request)<= {'mode'} for _,request,_ in obj.requests)
checks.append('service failure restores state and excludes validation controls from requests')
# Inject changes at the protocol boundary. The two rejection tests are the subjects.
class InvalidRead(fixture.MemoryConfig):
    def get_mode(self):
        super().get_mode()
        return None

class FailedRead(fixture.MemoryService):
    def call(self, service, request, timeout_s):
        response = super().call(service, request, timeout_s)
        return {"success": False, "error": "READ_FAILED"} if service == "get_mode" else response

def reject(obj):
    if isinstance(obj, fixture.MemoryConfig):
        setter.test_set_mode_invalid(obj, {"mode": "invalid"})
    else:
        service_setter.test_service_rejection(obj, {"parameters": {"mode": "invalid"},
                                                "expected_error": "MODE_INVALID", "timeout_s": 0.5})

def fail_read(obj, mutate=False):
    if isinstance(obj, fixture.MemoryConfig):
        read = obj.get_mode
        def get_mode():
            if mutate and len(obj.calls) == 2:
                obj.mode = "eco"
            value = read()
            return None if not mutate and len(obj.calls) == 3 else value
        obj.get_mode = get_mode
    else:
        call = obj.call
        def service_call(service, request, timeout_s):
            if mutate and len(obj.requests) == 2:
                obj.mode = "eco"
            response = call(service, request, timeout_s)
            if not mutate and len(obj.requests) == 3:
                return {"success": False}
            return response
        obj.call = service_call

for cls, failed, log in [(fixture.MemoryConfig, InvalidRead, "calls"),
                         (fixture.MemoryService, FailedRead, "requests")]:
    obj = failed()
    try:
        reject(obj)
    except AssertionError:
        assert [x[0] for x in getattr(obj, log)] == ["get_mode"]
        checks.append(cls.__name__ + " blocks write on invalid pre-read")
    else:
        raise AssertionError("matching failed reads passed")
    for mutate in (False, True):
        obj = cls()
        fail_read(obj, mutate)
        try:
            reject(obj)
        except AssertionError:
            assert [x[0] for x in getattr(obj, log)] == ["get_mode","set_mode","get_mode","set_mode","get_mode"]
            assert obj.mode == "idle"
            checks.append(cls.__name__ + (" changed after rejection" if mutate else " invalid post-read"))
        else:
            raise AssertionError("invalid observation accepted")
    obj = cls()
    obj.mode = "eco"
    reject(obj)
    assert obj.mode == "eco"
    checks.append(cls.__name__ + " other enum endpoint preserved")

def run_progress(devices, states, confirm, log):
    """Fictional bounded state exercise. Never wait on real time or real devices."""
    pending = []
    primary = None
    try:
        originals = [device.get_mode() for device in devices]
        assert all(mode in ("idle","eco") for mode in originals)
        for device, value in zip(devices, originals):
            pending.append((device, value))
            assert device.set_mode("eco") == {"accepted": True}
            assert device.get_mode() == "eco"
        stream = iter(states)
        for _ in range(3):
            state = next(stream, None)
            log.append(state)
            if state == "running":
                break
            if state != "waiting":
                return "unavailable"
        else:
            return "timeout"
        if not confirm:
            return "cancelled"
        if next(stream, None) != "running":
            return "ended"
        log.append("target")
        return "complete"
    except Exception as error:
        primary = error
        raise
    finally:
        errors = []
        for device, value in reversed(pending):
            try:
                result = device.set_mode(value)
                actual = device.get_mode()
                assert result == {"accepted": True} and actual == value
            except Exception as error:
                errors.append(error)
        if errors:
            failure = RuntimeError("recovery", errors)
            if primary is not None:
                raise primary from failure
            raise failure

for states, confirm, expected in [([],True,"unavailable"), (["waiting"]*4,True,"timeout"),
                                  (["running","ended"],True,"ended"), (["running"],False,"cancelled"),
                                  (["waiting"]*2+["running"]*2,True,"complete")]:
    log = []
    devices = [fixture.MemoryConfig(),fixture.MemoryConfig()]
    assert run_progress(devices, states, confirm, log) == expected
    assert ("target" in log) == (expected == "complete")
    if expected == "timeout":
        assert log == ["waiting"]*3
    assert all(o.mode == "idle" and o.calls[-2:] == [("set_mode","idle"),("get_mode",)] for o in devices)
    checks.append("progress " + expected)
try:
    run_progress([RestoreFailure(), BothFailure()], [], False, [])
except AssertionError as error:
    assert len(error.__cause__.args[1]) == 2
    checks.append("both cleanup errors retained with primary failure")
else:
    raise AssertionError("lost errors")
print(json.dumps({'passed':True,'checks':checks,'scope':'fictional memory SDK and Service only'},ensure_ascii=False,indent=2))
