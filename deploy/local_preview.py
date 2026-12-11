import json, os, pathlib, secrets, shutil, socket, subprocess, sys, tempfile, time
from urllib.request import Request, urlopen
root = pathlib.Path(__file__).resolve().parents[1]
work = root/'tmp'
work.mkdir(exist_ok=True)
run = pathlib.Path(tempfile.mkdtemp(dir=work, prefix='run-'))
mode = 'local'
token = secrets.token_urlsafe(24)
password = secrets.token_urlsafe(24)
env = dict(os.environ, AUTORAX_MODE=mode, ADMIN_TOKEN=token,
           STATIC_DIR=os.environ.get('AUTORAX_PREVIEW_STATIC_DIR',str(root/'frontend/dist')), WORKSPACE_PASSWORD=password,
           DATABASE_URL='sqlite:///'+(run/'api.db').as_posix(),
           LLM_PROVIDER='none', RETRIEVAL_BACKEND='bm25', PYTHONDONTWRITEBYTECODE='1')
for setting in ('APPROVAL_FOLLOWUP_WEBHOOK_URL','OPERATIONAL_SUBMISSION_WEBHOOK_URL','ORDER_PROCESSING_WEBHOOK_URL','REVIEW_SYNC_WEBHOOK_URL','ORDER_PROCESSING_TOKEN_FILE','OPERATIONAL_TOKEN_FILE','KNOWLEDGE_WEBHOOK_URL','OPERATIONAL_CHAT_WEBHOOK_URL'):
    env['N8N_'+setting]=''
env['OPENAI_API_KEY']=''
if not (root/'data/person1_handoff/02_DataCo_clean_deduplicated.csv').is_file():
    env.update(REPLAY_CSV=str(root/'data/samples/dataco_fixture.csv'),
               REPLAY_SOURCE_DATASET='dataco_fixture_synthetic.csv',
               REPLAY_DATA_CLASS='synthetic_test', REPLAY_REMOVED_ROWS='')
if not (root/'data/pack/autorax_data_layer_v1_1/data/recovery/scenario_definitions.csv').is_file():
    env['TWIN_DATA_DIR'] = str(root/'backend/tests/data/twin')

env['MANAGED_KNOWLEDGE_DIR']=str(run/'knowledge')
def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]
apiport=port()
base=f'http://127.0.0.1:{apiport}'
env['PUBLIC_WEB_URL']=base
def api(path,body=None,headers=None):
    data=None if body is None else json.dumps(body).encode()
    req=Request(base+path,data=data,headers={'X-Admin-Token':token,'Content-Type':'application/json',**(headers or {})})
    with urlopen(req,timeout=10) as resp:return json.load(resp)
with (run/'server.log').open('w') as log:
    server=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(apiport)],
                            cwd=root/'backend',env=env,stdout=log,stderr=log)
    try:
        for _ in range(300):
            try:api('/v1/workspace');break
            except OSError as exc:
                if server.poll() is not None: raise RuntimeError((run/'server.log').read_text()[-1400:])
                time.sleep(.2)
        else:raise RuntimeError('test API unavailable')
        features = {'scheduled_shipping_days': 4, 'category_name': 'Sporting Goods', 'customer_country': 'Puerto Rico', 'customer_segment': 'Consumer', 'customer_state': 'PR', 'department_name': 'Fitness', 'market': 'Pacific Asia', 'order_country': 'Indonesia', 'order_region': 'Southeast Asia', 'order_state': 'Java Occidental', 'order_year': 2018, 'order_month': 1, 'order_day_of_week': 2, 'order_hour': 22, 'product_category_id': 73, 'product_card_id': 1360, 'product_price': 327.75, 'item_quantity': 1, 'item_discount_rate': 0.039999999, 'shipping_mode': 'Standard Class'}
        reviewer=api('/v1/recovery/reviewers',{'reviewer_id':'planner','region':'*'})
        for eid in ('runtime-a','runtime-b'):
            api('/v1/events',dict(event_id=eid,source_record_id=eid,source_dataset='local-fixture',data_class='operational_input',order_metadata={'supplier_id':'DEMO-17'},features=features))
            rid=api('/v1/events/'+eid+'/recommendations',dict(risk_summary='Fixture delay',evidence_status='partial',recommended_actions=[
                dict(action='Check carrier',rationale='Review delay',evidence_ids=[],requires_human_approval=True)]))['recommendation_id']
            api(f'/v1/recommendations/{rid}/reviews',dict(decision='approved',reviewer='planner'),{'X-Reviewer-Token':reviewer['token']})
            iid=api(f'/v1/recovery/cases/{rid}')['handoff']['intervention_id']
            import uuid
            api('/v1/recovery/handoffs/'+iid+'/sandbox-failure',{'attempt_id':str(uuid.uuid4()),'kind':'temporary'})
        for child,parent in [('demo-c','runtime-b'),('demo-d','demo-c')]:
            api('/v1/events',dict(event_id=child,source_record_id=child,source_dataset='local-fixture',data_class='operational_input',order_metadata={'upstream_event_ids':[parent]},features=features))
        assert len(api('/v1/recovery/command/runtime-a/impact')['links'])==4
        assert api('/v1/recovery/exposure-groups')['group_count']==1
        assert b'<html' in urlopen(Request(base+'/administration',headers={'X-Admin-Token':token})).read().lower()
        from datetime import datetime, timezone, timedelta
        for index, (mode_name, days) in enumerate([("First Class",1),("Standard Class",4),("Second Class",2),("Same Day",0)]):
            ref = "AX-" + str(4101+index)
            shipment = api("/v1/shipments/analyze",dict(shipment_reference=ref,
                order_datetime=datetime.now(timezone.utc).isoformat(),
                features={**features,"shipping_mode":mode_name,"scheduled_shipping_days":days,"order_hour":9 if index==3 else 15}))
            due = (datetime.now(timezone.utc)+timedelta(hours=[-6,24,-2,-1][index])).replace(second=0,microsecond=0).isoformat()
            for version,(stage,location) in enumerate([("Factory","Cairo production hub"),("Storage in","Giza warehouse"),
                                                     ("Storage out","Giza loading bay"),("Shipping","Cairo distribution route")][:4-index]):
                payload = dict(stage=stage, location=location, version=version, strategy="Monitor",
                               email="customer@example.invalid",due=due,message=f"{stage} recorded at {location}.")
                req=Request(base+"/v1/dispatch/orders/"+shipment["event_id"],method="PUT",
                            data=json.dumps(payload).encode(),headers={"X-Admin-Token":token,"Content-Type":"application/json"})
                with urlopen(req,timeout=10) as resp:
                    result=json.load(resp)
                if version==0:
                    print(ref,result["access"],flush=True)
        if "--sandbox-source" in sys.argv[1:]:
            shipment = api("/v1/shipments/analyze", dict(shipment_reference="AX-SBX-4200",
                order_datetime=datetime.now(timezone.utc).isoformat(), features=features))
            event_id = shipment["event_id"]
            seed = dict(stage="Factory", location="Sandbox · Cairo factory",
                        due=(datetime.now(timezone.utc)-timedelta(hours=5)).isoformat(), version=0,
                        strategy="Monitor", message="Synthetic shipment started at the Cairo factory.")
            request = Request(base+"/v1/dispatch/orders/"+event_id, method="PUT",
                              data=json.dumps(seed).encode(),
                              headers={"X-Admin-Token":token,"Content-Type":"application/json"})
            with urlopen(request, timeout=10) as response:
                print("AX-SBX-4200",json.load(response)["access"],flush=True)
            print("Sandbox event ID:",event_id,flush=True)
        customer_password = secrets.token_urlsafe(18)
        account = api("/v1/dispatch/customers",dict(login="sample-customer",password=customer_password))
        tracked = [order["id"] for order in api("/v1/dispatch/orders") if order["reference"] in {"AX-4101","AX-4102"}]
        assignment = Request(base+"/v1/dispatch/customers/"+account["customer_id"]+"/orders", method="PUT",
            data=json.dumps(dict(event_ids=tracked)).encode(),
            headers={"X-Admin-Token":token,"Content-Type":"application/json"})
        with urlopen(assignment, timeout=10) as response:
            assert json.load(response)["assigned"] == 2
        print("Sample customer login: sample-customer", customer_password, flush=True)
        print("Reviewer credential:",reviewer["token"],flush=True)
        print(base,"operator",password,token,flush=True)
        server.wait()
    finally:
        server.terminate()




