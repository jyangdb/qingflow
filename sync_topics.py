"""Add new Q&A as verbatim topics with suggested reading groups; never rewrite reviewed topics."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Suggestions match the question text, not conclusions inferred from an answer.
RULES = {
    'air': r'空中|无人机|飞机|机库|机场|停机坪|航行外观|灯组',
    'heavy': r'重装|42\s*mm|42毫米|发射模块|发射机构|工作台|机械臂|能量单元|科技核心|电气隔离|短接|隔离板',
    'infantry': r'步兵',
    'sentry': r'哨兵',
    'dart': r'飞镖|镖架|飞镖引导',
    'radar': r'雷达|自定义终端|自定义客户端|mqtt|protobuf|custombyteblock|customcontrol',
    'mechanical': r'尺寸|结构|机械|装甲|安装|支架|限位|框架|重量|质量|摩擦轮|拨弹|弹舱|弹链|变形|收纳|伸展|底盘|隧道|坡度|科技核心|能量单元|关节|液压|气动',
    'electrical': r'电气|电控|电源|电池|供电|功率|电机|电容|电压|电流|can|通信|通讯|协议|图传|裁判系统|主控|遥控|芯片|电路|传感器|灯|充电|测速|线缆|短接|隔离|连接器|定位模块|mqtt|端子',
    'vision': r'视觉|算法|运算|算力|识别|相机|图传|雷达|自定义终端|小电脑|minipc|cpu|gpu|主板|内存|成品|散布|命中|加固|装甲|灯效|激光|定位|apriltag',
    'operations': r'报名|参赛|评审|考核|完整形态|开源|获奖|奖项|奖状|证书|资格|队员|操作手|指挥手|阵容|增益|复活|金币|控制度|控制权|罚|判定|无敌|前哨|兑换|干预|退赛|赛程|战队名|借用'
}
PROJECTS = [('air','空中系统'),('heavy','重装机器人'),('dart','飞镖系统'),
            ('infantry','步兵机器人'),('sentry','哨兵机器人'),('radar','通信与裁判系统')]


def main():
    path = ROOT / 'topics.json'
    topics = json.loads(path.read_text(encoding='utf-8'))
    covered = {str(i) for t in topics for i in t['ids']}
    with (ROOT / 'data' / 'RMU2027规则答疑.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    added = 0
    refreshed = 0
    existing = {str(t['ids'][0]): t for t in topics if t.get('verbatim') and len(t['ids']) == 1}
    for r in sorted(rows, key=lambda r: int(r['编号'])):
        rid = r['编号']
        keys = list(r)
        question, answer, manual = r[keys[6]], r[keys[8]], r[keys[5]]
        if rid in covered:
            if rid in existing:
                t = existing[rid]
                t['summary'] = answer or '（暂无反馈）'
                title = re.sub(r'\s+', ' ', question).strip()
                t['title'] = f'#{rid} · ' + (title[:72] + '…' if len(title) > 72 else title)
                if not answer:
                    t['status'] = '待反馈'
                elif t.get('status') == '待反馈':
                    t.pop('status')
                refreshed += 1
            continue
        readers = [group for group, pattern in RULES.items() if re.search(pattern, question, re.I)]
        if not readers:
            readers = ['common']
        project = next((name for group, name in PROJECTS if group in readers), None)
        if not project:
            project = '参赛事务' if 'operations' in readers else ('通信与裁判系统' if 'electrical' in readers else '通用制作规范')
        if re.search(r'隧道|堡垒|阵地|增益|控制度|复活|金币|前哨|兑换', question) and not any(g in readers for g, _ in PROJECTS):
            project = '场地与增益'
        # General ground rules are relevant to all three ground robot groups.
        if project in ('场地与增益', '通用制作规范') or ('装甲' in question and not any(g in readers for g in ('air','heavy','dart'))):
            readers = list(dict.fromkeys(readers + ['heavy', 'infantry', 'sentry']))
        title = re.sub(r'\s+', ' ', question).strip()
        if len(title) > 72:
            title = title[:72] + '…'
        kind = '制作规范' if '制作规范' in manual else ('流程向' if re.search(r'参赛手册|技术评审', manual) else '规则向')
        topics.append(dict(id=f'qa-{rid}', project=project, kind=kind, title=f'#{rid} · {title}',
            ids=[int(rid)], summary=answer or '（暂无反馈）', verbatim=True,
            suggested_readers=readers,
            note='新增原答逐条收录；兵种／部门为关键词建议分类，尚待人工核对。多问多答及图片上下文请对照完整原文。'))
        if not answer:
            topics[-1]['status'] = '待反馈'
        added += 1
    current = {r['编号'] for r in rows}
    if covered - current:
        raise ValueError(f'Previously indexed records missing from snapshot: {covered - current}')
    path.write_text(json.dumps(topics, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Added {added}, refreshed {refreshed} verbatim topics; reviewed summaries preserved. Review suggested classifications in topics.json.')


if __name__ == '__main__':
    main()
