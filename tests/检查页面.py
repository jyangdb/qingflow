"""Check visible reading controls and independent state in desktop/mobile Chrome."""
import html
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
page = (ROOT / 'index.html').read_text()
js = r'''
<script>
const checks=[];
try{
 const check=(ok,label)=>{if(!ok)throw Error(label);checks.push(label)};
 const choose=(id,value)=>{document.getElementById(id).value=value;document.getElementById(id).dispatchEvent(new Event('change',{bubbles:true}))};
 localStorage.removeItem(READ_KEY);readState={};reset();
 check(document.title==='答疑分类整理'&&document.querySelector('h1').textContent==='答疑分类整理','页面名称统一');
 check(document.querySelectorAll('.card').length===DATA.topics.length,'答疑全量渲染');
 check([...document.querySelectorAll('.card')].every(d=>!d.open),'默认全部收起');
 const first=document.querySelector('[data-read]'),id=first.dataset.read;
 check(first.closest('summary')===document.getElementById(id).querySelector('summary'),'复选框位于收起时可见的标题区');
 check(first.getBoundingClientRect().width>=32&&first.getBoundingClientRect().height>=32,'复选框尺寸至少32像素');
 check(first.getBoundingClientRect().height>0,'收起时复选框可见');
 check(first.getBoundingClientRect().right<=document.querySelector('.card-heading').getBoundingClientRect().left,'复选框位于标题最左侧');
 first.click();
 check(!document.getElementById(id).open,'勾选不展开条目');
 check(document.querySelector('[data-read="'+id+'"]').checked,'勾选状态可见');
 check(document.getElementById(id).classList.contains('is-read'),'已读条目视觉标记');
 check(document.getElementById(id).querySelector('.read-control span').textContent==='已读','收起时显示已读文字');
 check(JSON.parse(localStorage.getItem(READ_KEY))['all/'+id]===DATA.topics.find(t=>t.id===id).revision,'沿用原有浏览器记录格式');
 check(document.activeElement.dataset.read===id,'勾选后保留键盘焦点');
 document.getElementById(id).querySelector('.read-control span').click();
 check(!document.querySelector('[data-read="'+id+'"]').checked&&!document.getElementById(id).open,'点击状态文字可取消且不展开');
 document.getElementById(id).querySelector('.card-title').click();
 check(document.getElementById(id).open,'点击标题正常展开');
 document.querySelector('[data-read="'+id+'"]').click();
 check(document.getElementById(id).open,'展开状态勾选后保持展开');
 document.getElementById('collapse').click();
 check(!document.getElementById(id).open&&document.querySelector('[data-read="'+id+'"]').checked,'收起后仍能看到已读');
 readState=JSON.parse(localStorage.getItem(READ_KEY));render();
 check(document.querySelector('[data-read="'+id+'"]').checked,'恢复浏览器记录后状态保留');
 reset();choose('audience','common');const count=document.querySelectorAll('.card').length;
 const common=document.querySelector('[data-read]'),shared=common.dataset.read;common.click();
 choose('reading','read');check(document.querySelectorAll('.card').length===1,'仅看已读');
 choose('reading','unread');check(document.querySelectorAll('.card').length===count-1,'仅看未读');
 choose('reading','');choose('audience','infantry');
 check(!document.querySelector('[data-read="'+shared+'"]').checked,'组别分别记录');
 choose('audience','common');check(document.querySelector('[data-read="'+shared+'"]').checked,'返回组别保留记录');
 DATA.topics.find(t=>t.id===shared).revision='changed';render();
 check(!document.querySelector('[data-read="'+shared+'"]').checked,'内容变化后恢复未读');
 check(document.documentElement.scrollWidth<=innerWidth,'页面无横向溢出');
 localStorage.removeItem(READ_KEY);
 document.body.dataset.testResult=JSON.stringify({ok:true,checks:checks.length,width:innerWidth});
}catch(e){document.body.dataset.testResult=JSON.stringify({ok:false,error:e.message,checks})}
</script>
'''
with tempfile.TemporaryDirectory(prefix='qingflow-read-check-') as temp:
    root = Path(temp)
    (root / 'test.html').write_text(page.replace('</body>', js + '</body>'))
    for width in (1440, 390):
        target = root / 'test.html'
        if width == 390:
            target = root / 'mobile.html'
            target.write_text('''<!doctype html><html><body style="margin:0"><iframe id="mobile" src="test.html" style="border:0;width:390px;height:1100px"></iframe><script>
const timer=setInterval(()=>{const value=document.getElementById('mobile').contentDocument?.body?.dataset.testResult;if(value){document.body.dataset.testResult=value;clearInterval(timer)}},50);
</script></body></html>''')
        result = subprocess.run(['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            '--headless','--disable-gpu','--no-first-run','--no-default-browser-check',
            '--user-data-dir='+str(root/f'profile-{width}'),'--allow-file-access-from-files',
            f'--window-size={width},1100','--force-device-scale-factor=1','--virtual-time-budget=4000',
            '--dump-dom',target.as_uri()],capture_output=True,text=True,timeout=60)
        match = re.search(r'data-test-result="([^"]+)"',result.stdout)
        if not match:
            raise RuntimeError('Chrome 未完成检查：'+result.stderr[-800:])
        output=json.loads(html.unescape(match.group(1)))
        print(json.dumps(output,ensure_ascii=False))
        assert output['ok'] and output['width']==width,output
