"""Install the built APK and exercise its own debug WebView on an isolated emulator.
No personal browser, GPU model or paid API is used. UI checks complement, not replace,
a real phone's picker/share/video tests.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
import websocket

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/android-checks'
OUT.mkdir(parents=True, exist_ok=True)
APP = os.environ.get('ANDROID_APP_ID', 'com.latula.mobile')
PAIR_ADDRESS = 'https://relay.example.invalid/latula/v1/devices/fixture-device'
PAIR_TOKEN = 'fixture-mobile-'+'x'*32
seq = 0
ws = None
server = subprocess.Popen([sys.executable, str(ROOT / 'frontend/tests/protocol-server.py')], stdout=(OUT / 'fixture.log').open('w'), stderr=subprocess.STDOUT,
                          env={**os.environ, 'LATULA_LARGE_REMOTE_CATALOG': '1'})

relay = subprocess.Popen([sys.executable,str(ROOT/'remote/tests/integration-fixture.py')],stdout=(OUT/'remote-fixture.log').open('w'),stderr=subprocess.STDOUT)

def adb(*args, **kwargs):
    return subprocess.check_output(['adb', *args], **kwargs)

def screenshot(name):
    time.sleep(0.5)  # Allow WebView compositing to catch up with DOM assertions.
    (OUT / (name + '.png')).write_bytes(adb('exec-out', 'screencap', '-p'))

def attach():
    global ws
    for _ in range(40):
        sockets = adb('shell', 'cat', '/proc/net/unix', text=True)
        pid = adb('shell', 'pidof', APP, text=True).strip().split()[0]
        match = re.search(r'@(webview_devtools_remote_' + re.escape(pid) + r')\b', sockets)
        if match:
            adb('forward', 'tcp:9222', 'localabstract:' + match[1])
            try:
                pages = json.load(urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=2))
                target = next((p for p in pages if p.get('type') == 'page' and p.get('webSocketDebuggerUrl')), None)
                if target:
                    ws = websocket.create_connection(target['webSocketDebuggerUrl'], timeout=40, suppress_origin=True)
                    return
            except Exception:
                pass
        time.sleep(1)
    raise AssertionError('APK debug WebView did not become available')

def js(expression):
    global seq
    seq += 1
    ws.send(json.dumps({'id': seq, 'method': 'Runtime.evaluate', 'params': {'expression': expression, 'awaitPromise': True, 'returnByValue': True}}))
    while True:
        response = json.loads(ws.recv())
        if response.get('id') != seq:
            continue
        assert 'error' not in response, response
        result = response['result']
        assert 'exceptionDetails' not in result, result
        return result.get('result', {}).get('value')

def wait_text(text):
    # A new Android WebView exposes DevTools before its document/body exists.
    # Poll across initial document/context changes instead of failing startup early.
    for _ in range(180):
        try:
            if js("Boolean(document.body?.innerText?.includes(" + json.dumps(text) + "))"):
                print('UI ready:', text, flush=True)
                return
        except websocket.WebSocketException:
            attach()
        except AssertionError:
            pass
        time.sleep(0.25)
    raise AssertionError('UI timeout: ' + text + '; page=' + str(js('document.body?.innerText')))

def wait_orientation(landscape):
    for _ in range(80):
        if js('innerWidth > innerHeight') == landscape:
            return
        time.sleep(0.25)
    raise AssertionError('Android viewport did not reach the expected screen orientation')


def click(text):
    js("(()=>{const b=[...document.querySelectorAll('button')].find(b=>b.getAttribute('aria-label')===" + json.dumps(text) + "||b.textContent.trim()===" + json.dumps(text) + ");if(!b)throw Error('Missing button');b.click()})()")

def field(label, value):
    js("(()=>{const label=[...document.querySelectorAll('label')].find(x=>x.textContent.trim()===" + json.dumps(label) + ");if(!label)throw Error('Missing label');const input=document.getElementById(label.htmlFor);input.value=" + json.dumps(value) + ";input.dispatchEvent(new Event('input',{bubbles:true}))})()")

def stop_app():
    global ws
    if ws:
        ws.close();ws=None
        adb('forward','--remove','tcp:9222')
    adb('shell','am','force-stop',APP)

def start_app():
    adb('shell','am','start','-W','-n',APP+'/.MainActivity')
    attach()

def config_record(key):
    return js("new Promise((resolve,reject)=>{const open=indexedDB.open('latula-v1');open.onerror=()=>reject(open.error);open.onsuccess=()=>{const db=open.result,request=db.transaction('config').objectStore('config').get("+json.dumps('android-v2:'+key)+");request.onsuccess=()=>{db.close();resolve(request.result)};request.onerror=()=>reject(request.error)}})")

def package_uid():
    return adb('shell','cmd','package','list','packages','-U',APP,text=True).strip()

try:
    graph = json.loads((ROOT / 'frontend/tests/fixtures/basic-api.json').read_text())
    previous = os.environ.get('ANDROID_PREVIOUS_APK_PATH')
    old_uid = None
    if previous:
        adb('install','-r',previous)
        old_uid = package_uid()
        start_app();wait_text('v0.06.5')
        old_config = {'activeId':'','workbenchRevision':'before-hotfix','pairedAddresses':[PAIR_ADDRESS],
            'workflows':[{'id':'before-hotfix','name':'保留的旧远程配置','provider':'comfy','address':PAIR_ADDRESS,
                'remote':True,'checkedAddress':PAIR_ADDRESS,'connection':'ready','graph':graph,'fields':[],
                'objectInfo':{'UnrelatedTestNode0':{'description':'legacy-catalog-'*14000}}}]}
        old_workbench = {'revision':'before-hotfix','drafts':{'before-hotfix':{'2::text':'保留旧版草稿'}},'modules':{}}
        old_orders = {'before-hotfix':['2::text']}
        js("(async()=>{const cap=window.Capacitor;for(const [key,value] of Object.entries("+json.dumps({
            'latula-config-v1':old_config, 'latula-workbench-v1':old_workbench, 'latula-prompt-orders-v1':old_orders
        })+"))await cap.nativePromise('Preferences','set',{key,value:JSON.stringify(value)});"
            "await cap.nativePromise('LatulaCredentials','set',"+json.dumps({'slot':PAIR_ADDRESS,'value':PAIR_TOKEN})+");return true})()")
        # Preferences.apply() queues a disk write; wait for the old file to contain our seed before stopping.
        for _ in range(40):
            try:
                if 'before-hotfix' in adb('shell','run-as',APP,'cat','shared_prefs/CapacitorStorage.xml',text=True,stderr=subprocess.DEVNULL):break
            except subprocess.CalledProcessError:pass
            time.sleep(.25)
        else:raise AssertionError('Old APK did not persist its test configuration')
        stop_app()
    adb('install', '-r', os.environ.get('ANDROID_APK_PATH',str(ROOT / 'output/latula-v0.01-test.apk')))
    adb('logcat', '-c')
    start_app()
    wait_text('装配工作流')
    if old_uid:
        assert package_uid()==old_uid,'Cover upgrade must preserve the original application UID'
        state=config_record('main')
        assert state['workflows'][0]['name']=='保留的旧远程配置' and state['workflows'][0]['connection']=='ready'
        assert state['pairedAddresses']==[PAIR_ADDRESS] and state['workflows'][0]['objectInfo']=={}
        assert config_record('workbench')==old_workbench and config_record('prompt-orders')==old_orders
        assert js("(async()=>Boolean((await window.Capacitor.nativePromise('LatulaCredentials','get',"+
                  json.dumps({'slot':PAIR_ADDRESS})+")).value))()") is True
    screenshot('01-home-installed')
    click('设置')
    wait_text('旅途设置')
    screenshot('02-settings-native')
    # Exercise Android's native back listener, not a simulated DOM navigation.
    adb('shell', 'input', 'keyevent', '4')
    wait_text('装配工作流')
    click('进入工作流')
    wait_text('导入 ComfyUI 工作流')
    click('导入 ComfyUI 工作流')
    wait_text('ComfyUI 服务地址')
    field('ComfyUI 服务地址', 'http://10.0.2.2:5173/mock')
    js("(()=>{const input=document.querySelector('input[aria-label=\"导入工作流文件\"]');const d=new DataTransfer();d.items.add(new File([JSON.stringify(" + json.dumps(graph, ensure_ascii=False) + ")],'native-test.json',{type:'application/json'}));input.files=d.files;input.dispatchEvent(new Event('change',{bubbles:true}))})()")
    wait_text('素材输入')
    click('测试连接 · 完善自动装配')
    wait_text('节点字段已更新')
    field('工作流名称', 'Android 安装验证')
    click('保存并装配')
    wait_text('进入工作流')
    click('进入工作流')
    wait_text('进入画布')
    wait_orientation(False)
    click('进入画布')
    wait_text('进入全屏')
    click('进入全屏')
    wait_orientation(True)
    wait_text('查看进度')
    assert js("getComputedStyle(document.querySelector('.canvas-viewport')).backgroundImage") == 'none'
    click('全图定位')
    click('查看进度')
    wait_text('暂无任务')
    click('关闭进度')
    screenshot('canvas-fullscreen-landscape')
    click('返回画布')
    wait_orientation(False)
    click('进入模块化')
    wait_text('参考图片')
    field('正向提示词', 'Android 原生网络协议验证')
    js("(()=>{const input=document.querySelector('input[type=file][aria-label=\"参考图片\"]');const d=new DataTransfer();d.items.add(new File(['<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"64\" height=\"64\"><rect width=\"64\" height=\"64\" fill=\"gold\"/></svg>'],'native-reference.svg',{type:'image/svg+xml'}));input.files=d.files;input.dispatchEvent(new Event('change',{bubbles:true}))})()")
    screenshot('03-workbench-installed')
    click('提交工作流')
    wait_text('已完成')
    click('查看任务')
    wait_text('使用相同参数')
    screenshot('04-result-native')
    jobs = json.load(urllib.request.urlopen('http://127.0.0.1:5173/test-captured'))
    assert len(jobs) == 1, jobs
    job = next(iter(jobs.values()))
    assert job['uploads'][0]['size'] > 0, job
    assert job['request']['prompt']['2']['inputs']['text'] == 'Android 原生网络协议验证', job
    assert job['request']['prompt']['1']['inputs']['image'] == 'latula/uploaded-reference.png', job
    click('收藏任务')
    time.sleep(0.5)  # Let the IndexedDB transaction commit before killing the process.
    # Cold process restart tests native Preferences + WebView history persistence.
    ws.close()
    ws = None
    adb('forward', '--remove', 'tcp:9222')
    adb('shell', 'am', 'force-stop', APP)
    adb('shell', 'am', 'start', '-W', '-n', APP + '/.MainActivity')
    attach()
    wait_text('Android 安装验证')
    click('历史任务')
    wait_text('已收藏')
    screenshot('05-history-after-restart')
    click('返回主页')
    click('装配工作流')
    click('接入 RunningHub 工作流')
    wait_text('工作流链接或 ID')
    # The test alone redirects the fixed official origin to the local fixture.
    # Production has no origin override and this does not call any paid service.
    js("""(()=>{
      const rewrite=url=>typeof url==='string'&&url.startsWith('https://www.runninghub.cn/')?'http://10.0.2.2:5173/rh'+new URL(url).pathname:url;
      // Capacitor's constructor re-patches XHR prototypes for every instance.
      // Redirect at its native HTTP bridge so fetch AND multipart use real native transport locally.
      const cap=window.Capacitor,native=cap.nativePromise.bind(cap);window.__fixtureNativeUrls=[];
      cap.nativePromise=(plugin,method,options,...args)=>{
        if(plugin==='CapacitorHttp'&&method==='request'){
          options={...options,url:rewrite(options.url)};
          if(options.url.startsWith('https://www.runninghub.cn/'))throw Error('Fixture isolation failed');
          window.__fixtureNativeUrls.push(options.url);
        }
        return native(plugin,method,options,...args);
      };
    })()""")
    field('工作流链接或 ID','https://www.runninghub.cn/workflow/2121823324379631618?source=workspace')
    field('RunningHub API Key','fixture-only-not-a-real-api-key')
    click('验证密钥 · 读取云端工作流')
    wait_text('完整工作流已装配')
    # Wait for the metadata read to finish, not just the graph import.
    for _ in range(120):
        if js("!document.querySelector('button.wood-button.wide[disabled]')"):break
        time.sleep(0.25)
    field('工作流名称','RunningHub 安装验证')
    click('保存并装配');wait_text('进入工作流');click('进入工作流');click('进入模块化');wait_text('运行模块')
    js("document.querySelector('[data-output-id=\"10\"] > button').click()")
    wait_text('正向提示词')
    field('正向提示词','RunningHub Android 通用装配验证')
    def choose_image(label,name):
        js("""(async()=>{const input=document.querySelector('input[type=file][aria-label=' + JSON.stringify(%s) + ']');const canvas=document.createElement('canvas');canvas.width=canvas.height=64;const c=canvas.getContext('2d');c.fillStyle='#d4a45f';c.fillRect(0,0,64,64);const blob=await new Promise(r=>canvas.toBlob(r,'image/png'));const d=new DataTransfer();d.items.add(new File([blob],%s,{type:'image/png'}));input.files=d.files;input.dispatchEvent(new Event('change',{bubbles:true}))})()""" % (json.dumps(label),json.dumps(name)))
    choose_image('参考图片','reference.png');choose_image('批量添加参考图','reference-2.png')
    js("document.querySelector('[data-output-id=\"91\"] > button').click()")
    wait_text('当前没有常用提示词节点。');choose_image('参考图片','inactive.png')
    js("document.querySelector('[data-output-id=\"10\"] > button').click()")
    wait_text('正向提示词')
    assert js("document.querySelector('textarea').value")=='RunningHub Android 通用装配验证'
    assert js("document.querySelectorAll('.reference-rack .media-drop.filled').length")==2
    js("document.querySelector('.advanced-modules').open=true")
    wait_text('节点 93')
    js("(()=>{const select=document.querySelector('select[aria-label=\"节点 93运行状态\"]');select.value='bypass';select.dispatchEvent(new Event('change',{bubbles:true}))})()")
    def select_field(field_id,value):
        js("(()=>{const s=document.getElementById("+json.dumps('field-'+field_id)+");s.value="+json.dumps(value)+";s.dispatchEvent(new Event('change',{bubbles:true}))})()")
    select_field('4::sampler_name','dpmpp_2m')
    assert js("document.querySelectorAll('.operation-module').length")==4
    assert js("document.getElementById('field-9::ckpt_name')===null")
    js("document.querySelector('.advanced-modules').open=true")
    wait_text('节点 9')
    js("document.querySelector('.advanced-node[data-node-id=\"9\"] .advanced-node-toggle').click()")
    for _ in range(40):
        if js("document.getElementById('field-9::ckpt_name')!==null"):break
        time.sleep(0.1)
    select_field('9::ckpt_name','fixture-alternative.safetensors')
    screenshot('06-generic-workbench')
    click('画遮罩');wait_text('遮罩画板')
    for _ in range(120):
        if js("document.querySelector('.mask-canvas')?.width===64"):break
        time.sleep(0.25)
    js("(()=>{const c=document.querySelector('.mask-canvas'),b=c.getBoundingClientRect();for(const [type,x] of [['pointerdown',.4],['pointermove',.6],['pointerup',.6]])c.dispatchEvent(new PointerEvent(type,{pointerId:1,clientX:b.x+b.width*x,clientY:b.y+b.height*.5,bubbles:true}))})()")
    screenshot('07-mask-editor-native');click('保存遮罩');wait_text('编辑遮罩')
    click('提交工作流');wait_text('已完成');click('查看任务');wait_text('使用相同参数')
    screenshot('08-generic-result')
    rh_jobs=json.load(urllib.request.urlopen('http://127.0.0.1:5173/test-runninghub'))
    assert len(rh_jobs)==1,rh_jobs
    request=next(iter(rh_jobs.values()))['request'];rh_graph=json.loads(request['workflow'])
    assert '91' not in rh_graph and '90' not in rh_graph and '93' not in rh_graph
    assert rh_graph['4']['inputs']['model']==['9',0]
    assert rh_graph['4']['inputs']['sampler_name']=='dpmpp_2m'
    assert rh_graph['9']['inputs']['ckpt_name']=='fixture-alternative.safetensors'
    assert rh_graph['2']['inputs']['text']=='RunningHub Android 通用装配验证'
    assert rh_graph[rh_graph['94']['inputs']['image2'][0]]['class_type']=='LoadImage'
    assert rh_graph[rh_graph['6']['inputs']['mask'][0]]['class_type']=='LoadImageMask'
    assert rh_graph[rh_graph['6']['inputs']['mask'][0]]['inputs']['channel']=='red'
    assert len(next(iter(rh_jobs.values()))['uploads'])==3
    assert js("window.__fixtureNativeUrls.some(url=>url.includes('/rh/openapi/v2/media/upload/binary'))") is True
    # Keystore ciphertext is checked on disk, and decryption must survive process death.
    encrypted=adb('shell','run-as',APP,'cat','shared_prefs/latula-credentials.xml',text=True)
    assert 'fixture-only-not-a-real-api-key' not in encrypted and 'name="value"' in encrypted
    ws.close();ws=None
    adb('forward','--remove','tcp:9222')
    adb('shell','am','force-stop',APP)
    adb('shell','am','start','-W','-n',APP+'/.MainActivity')
    attach();wait_text('RunningHub 安装验证');click('进入工作流');click('进入模块化');wait_text('提交工作流')
    assert js("document.getElementById('workbench-key').value==='fixture-only-not-a-real-api-key'") is True
    assert len(json.load(urllib.request.urlopen('http://127.0.0.1:5173/test-runninghub')))==1,'Restart must not resubmit'
    screenshot('09-key-restored')
    # Native app uses the actual first-party relay and connector on the isolated host.
    # Only the test rewrites the fictitious HTTPS origin to the host fixture.
    rewrite_origin="""(()=>{const cap=window.Capacitor,native=cap.nativePromise.bind(cap);cap.nativePromise=(p,m,o,...args)=>{if(p==='CapacitorHttp'&&m==='request'&&o.url.startsWith('https://relay.example.invalid/'))o={...o,url:o.url.replace('https://relay.example.invalid','http://10.0.2.2:5174')};if(p==='Preferences'&&m==='set')throw Error('Workflow configuration used the old Android write path');return native(p,m,o,...args)}})()"""
    js(rewrite_origin)
    click('返回主页');click('装配工作流');click('配对远程电脑');wait_text('手机配对 JSON')
    if old_uid:
        for _ in range(60):
            if js("document.querySelector('#paired-computer')?.value==="+json.dumps(PAIR_ADDRESS)):break
            time.sleep(.25)
        else:raise AssertionError('Old pairing was not offered without re-entry')
    else:
        field('手机配对 JSON',json.dumps({'address':PAIR_ADDRESS,'token':PAIR_TOKEN}))
    js("(()=>{const input=document.querySelector('input[aria-label=\"导入工作流文件\"]');const d=new DataTransfer();d.items.add(new File([JSON.stringify(" + json.dumps(graph,ensure_ascii=False) + ")],'remote-test.json',{type:'application/json'}));input.files=d.files;input.dispatchEvent(new Event('change',{bubbles:true}))})()")
    wait_text('素材输入');click('测试连接 · 完善自动装配');wait_text('节点字段已更新')
    field('工作流名称','拉图远程安装验证');click('保存并装配');wait_text('工作流已装配')
    stop_app();start_app();wait_text('拉图远程安装验证');js(rewrite_origin)
    persisted=config_record('main');selected=next(w for w in persisted['workflows'] if w['id']==persisted['activeId'])
    assert selected['name']=='拉图远程安装验证' and selected['connection']=='ready' and selected['checkedAddress']==PAIR_ADDRESS
    assert 'UnrelatedTestNode0' not in selected['objectInfo'] and 'KSampler' in selected['objectInfo']
    assert len(json.dumps(persisted))<200_000,'Unused node definitions must not be saved'
    click('进入工作流');click('进入模块化');wait_text('正向提示词')
    print('Android remote route:',js("document.querySelector('.intro p')?.textContent"),flush=True)
    field('正向提示词','远程通道原生测试');choose_image('参考图片','remote.png')
    click('提交工作流');wait_text('已完成');click('查看任务');wait_text('使用相同参数')
    for _ in range(120):
        if js("Boolean(document.querySelector('.output-card img')?.naturalWidth)"):break
        time.sleep(.25)
    assert js("Boolean(document.querySelector('.output-card img')?.naturalWidth)")
    screenshot('10-remote-result')
    assert len(json.load(urllib.request.urlopen('http://127.0.0.1:5173/test-captured')))==2
    import hashlib,base64
    slot='latula-remote-'+base64.urlsafe_b64encode(hashlib.sha256(PAIR_ADDRESS.encode()).digest()).decode().rstrip('=')
    cipher=adb('shell','run-as',APP,'cat','shared_prefs/'+slot+'.xml',text=True)
    assert PAIR_TOKEN not in cipher and 'name="value"' in cipher
    logs = adb('logcat', '-d', '-s', 'AndroidRuntime:E', text=True)
    (OUT / 'android-runtime.log').write_text(logs)
    assert 'FATAL EXCEPTION' not in logs, logs
    (OUT / 'summary.txt').write_text('PASS: Android 15 API 35 emulator: install/launch/settings/native back and landscape canvas orientation restore; ComfyUI import/schema/native HTTP upload/submit/result/favorite/restart. RunningHub local fixture: generic schema, runtime module switching with retained drafts/files, typed bypass, model/sampler dropdowns, two images and drawn MASK in native upload, one submit, V2 results; Android Keystore ciphertext and cold-restart decryption; no automatic resubmit or AndroidRuntime fatal exception. First-party remote relay: large node catalog, verified assembly across a cold restart, native upload, task and authenticated result. '+('Signed v0.06.5 cover upgrade retained app UID, settings, drafts, prompt order and pairing. ' if old_uid else '')+'No real platform API, GPU generation, physical phone picker or paid API used.\n')
    print((OUT / 'summary.txt').read_text())
except Exception:
    screenshot('failure')
    (OUT / 'logcat.txt').write_bytes(adb('logcat', '-d'))
    if ws:
        try:
            (OUT / 'page.txt').write_text(js('document.body.innerText') or '')
        except Exception:
            pass
    raise
finally:
    if ws:
        ws.close()
    relay.terminate();relay.wait(timeout=10)
    server.terminate()
    server.wait(timeout=10)
