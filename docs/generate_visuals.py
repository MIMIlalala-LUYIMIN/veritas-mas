"""Rebuild the original README diagrams using only the Python standard library.

All wording describes platform control flow or the fictional F02 teaching case.
No dataset media, external fonts, images, scripts or network resources are used.
Run from the repository root: python -B docs/generate_visuals.py
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent / 'assets'
INK, MUTED, GREEN, GOLD, LINE = '#1d304a', '#52677a', '#096f67', '#976126', '#d5e2e6'
FONT = 'Segoe UI, Microsoft YaHei, Noto Sans CJK SC, sans-serif'


class Figure:
    def __init__(self, title, description, height):
        # XML namespace is an identifier, never a fetched resource.
        namespace = 'http' + '://www.w3.org/2000/svg'
        self.parts = [f'<svg xmlns="{namespace}" width="1200" height="{height}" viewBox="0 0 1200 {height}" role="img" aria-labelledby="title desc">',
                      f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>']
        self.box(0, 0, 1200, height, '#f3f7f8', 0, '#f3f7f8')

    def box(self, x, y, w, h, fill='white', radius=15, stroke=LINE):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}"/>')

    def text(self, x, y, lines, size=19, color=INK, weight=400, anchor='start', gap=None):
        if isinstance(lines, str):
            lines = [lines]
        gap = gap or size * 1.5
        self.parts.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">')
        for i, line in enumerate(lines):
            self.parts.append(f'<tspan x="{x}" dy="{0 if i == 0 else gap}">{escape(line)}</tspan>')
        self.parts.append('</text>')

    def arrow(self, x1, y1, x2, y2, color=GREEN):
        self.parts.append(f'<path d="M{x1} {y1} L{x2} {y2}" fill="none" stroke="{color}" stroke-width="2"/>')
        if x1 == x2:
            d = f'M{x2-5} {y2-8} L{x2} {y2} L{x2+5} {y2-8}'
        else:
            tail = x2 - 8 if x2 > x1 else x2 + 8
            d = f'M{tail} {y2-5} L{x2} {y2} L{tail} {y2+5}'
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"/>')

    def save(self, filename):
        OUT.mkdir(exist_ok=True)
        (OUT / filename).write_text('\n'.join(self.parts + ['</svg>']) + '\n', encoding='utf-8')


def overview(zh=False):
    def t(en, cn): return cn if zh else en
    f = Figure(t('How reviewers share evidence', '智能体如何接力核查'),
               t('Two input routes meet at symmetric review and a report for human review.',
                 '无卷宗与有卷宗两条路径，最终汇合至对称复核与人工审阅报告。'), 754)
    f.text(44, 52, t('Evidence moves between roles', '让证据在角色之间接力'), 30, weight=700)
    f.text(44, 86, t('Current control flow · no dossier is exposed to Route 1 tools', '当前执行流程 · 路线一工具只检查内部材料'), 17, MUTED)
    f.box(420, 112, 360, 64, '#e6f3ee')
    f.text(600, 151, t('Statements + optional dossier', '陈述＋可选外部卷宗'), 20, GREEN, 600, 'middle')
    f.arrow(420, 144, 235, 144)
    f.arrow(235, 144, 235, 199)
    f.arrow(780, 144, 965, 144)
    f.arrow(965, 144, 965, 199)
    f.box(44, 208, 516, 260)
    f.box(640, 208, 516, 260)
    f.text(70, 245, t('ROUTE 1 · No dossier', '路线一 · 无外部卷宗'), 22, GREEN, 700)
    f.text(666, 245, t('ROUTES 1 + 2 · Dossier available', '路线一＋二 · 有外部卷宗'), 22, GREEN, 700)
    f.text(70, 286, t(['Triage → context reviewer', 'Find original statements and speakers.',
                      'Check references and surrounding context.', 'Record what evidence is still missing.'],
                     ['初筛锚点 → 语境核查', '找原话、核对发言人和片段编号。',
                      '展开上下文，检查引文是否匹配。', '把缺失的独立证据写入待调清单。']), 19, gap=38)
    f.text(666, 286, t(['Context → timeline / math → cross-record', 'Separate claims → inspect original records.',
                       'Pass identifiers → find related addenda.', 'Verify quotations and calculations.'],
                      ['语境核查 → 时间与金额 → 跨记录核查', '拆出主张，再检索并调阅原件。',
                       '交出编号，供下一位专家查补充记录。', '逐字核引，并复算时间或金额。']), 19, gap=38)
    f.arrow(300, 468, 300, 495)
    f.arrow(900, 468, 900, 495)
    f.box(176, 504, 848, 84, '#faf2e5')
    f.text(600, 536, t('Symmetric review: support + challenge + rejected overclaims', '对称复核：支持证据＋质疑证据＋排除过度推断'), 21, GOLD, 600, 'middle')
    f.text(600, 566, t('One review role checks both sides before synthesis.', '由同一复核角色审查两侧依据，再交给综合整理。'), 17, MUTED, anchor='middle')
    f.arrow(600, 588, 600, 615)
    f.box(176, 624, 848, 62, '#e6f3ee')
    f.text(600, 662, t('Synthesis → claim matrix, questions, evidence requests → human review', '综合整理 → 主张矩阵、质证问题、待调材料 → 人工复核'), 20, GREEN, 600, 'middle')
    f.text(44, 722, t('Optional media observations join context review. Optional gating applies only to limited information.',
                      '有音视频时可增加视听观察；门控只适用于有限信息模式，默认关闭。'), 16, MUTED)
    f.save('workflow-zh.svg' if zh else 'workflow-en.svg')


def debate(zh=False):
    def t(en, cn): return cn if zh else en
    f = Figure(t('F02: challenge, investigate, revise', 'F02：提出质疑、调证、修正解释'),
               t('Editorial paraphrases of the original fictional offline example; no model evaluation or real case data.',
                 '原创虚构离线案例的流程转述；不是模型评测，也不含真实案件数据。'), 1010)
    f.text(44, 52, t('How a challenge becomes a checkable question', '一个疑点如何变成可核查的问题'), 29, weight=700)
    f.text(44, 87, t('F02 · Original fictional case · Offline walkthrough · Paraphrased commentary',
                     'F02 · 原创虚构案例 · 离线教学脚本 · 以下对话为流程转述'), 17, MUTED)
    f.box(44, 112, 1112, 76, '#e6f3ee')
    f.text(68, 143, t('Statement: locked room B at 19:30; did not return that night.',
                      '陈述：19:30锁上B室，当晚没有返回。'), 20, GREEN, 600)
    f.text(68, 172, t('Two separate claims need different supporting records.', '锁门时间与是否返回是两条主张，需要分别核查。'), 17, MUTED)
    rows = [
        (t('01 · Context review', '01 · 语境核查'),
         t(['Separate the lock-time claim from the no-return claim.', 'Keep T001 / T002 references for later review.'],
           ['把锁门时间与当晚未返回拆成两条主张。', '保留T001／T002编号，供后续角色核查。']), GREEN),
        (t('02 · Timeline & math', '02 · 时间与金额'),
         t(['DF02_1 shows 20:30:08: why is it about an hour later?', 'Pass controller CR-47 and the time difference onward.'],
           ['DF02_1记录20:30:08，为何比陈述晚约一小时？', '交出控制器CR-47和时间差，供下一位专家追查。']), GOLD),
        (t('03 · Cross-record review', '03 · 跨记录核查'),
         t(['Use CR-47 to find DF02_2: the clock was 60 minutes fast.', 'Corrected time is 19:30:08; the apparent mismatch is explained.'],
           ['按CR-47找到DF02_2：设备时钟快60分钟。', '校正后为19:30:08，原先的时间冲突得到解释。']), GREEN),
        (t('04 · Symmetric review', '04 · 对称复核'),
         t(['Support: the corrected lock time is consistent with the statement.', 'Challenge: this does not establish that there was no later return.'],
           ['支持：校正后的锁门时间与陈述精度一致。', '质疑：这仍不能独立证实当晚没有返回。']), GOLD),
        (t('05 · Synthesis', '05 · 综合整理'),
         t(['Record the time claim as explained by an addendum.', 'Leave the no-return claim unresolved; request the spare-key register.'],
           ['把时间主张记为“补充记录已解释”。', '未返回主张仍待核查；请求当晚备用钥匙领用登记。']), GREEN),
    ]
    for i, (role, lines, color) in enumerate(rows):
        y = 214 + i * 138
        f.box(44, y, 1112, 112)
        f.box(44, y, 7, 112, color, 2, color)
        f.text(68, y+37, role, 19, color, 700)
        f.text(356, y+37, lines, 19, gap=33)
        if i < len(rows)-1:
            f.arrow(601, y+114, 601, y+134)
    f.box(44, 919, 1112, 53, '#e6f3ee')
    f.text(68, 952, t('Evidence-led handoffs, then review of both sides. Final decisions remain with a human.',
                      '依据证据交接，再审查支持与质疑两侧；最终判断交由专业人员复核。'), 18, GREEN, 600)
    f.save('debate-zh.svg' if zh else 'debate-en.svg')


if __name__ == '__main__':
    for chinese in (False, True):
        overview(chinese)
        debate(chinese)
    print('Rebuilt four original English/Chinese SVG diagrams.')
