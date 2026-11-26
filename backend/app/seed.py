"""种子数据：管理员 / 12道工序 / 27种针法 / 纹样 / 传承人 / 多媒体 / 关联"""
import logging
import urllib.parse
from pathlib import Path

from sqlalchemy.orm import Session

from .models import (
    User, CraftProcess, NeedleTechnique, Pattern, Inheritor, MediaResource,
    ProcessNeedle, NeedlePattern, OperationLog, OralTranscript,
)
from .security import hash_password

logger = logging.getLogger(__name__)

# 十二道核心工序（含服饰/人物/双面绣分支；元组末位为组内序号 sub_seq，0=非分支）
PROCESSES = [
    ("绣前准备", "准备", "通用", 1, 12.0, "清点丝线、底料与绷架工具，规划绣制批次与工序衔接。", 0),
    ("画稿设计", "准备", "通用", 2, 24.0, "依据纹样题材绘制绣稿，确定构图、分色与针法编排预案。", 0),
    ("选料裁剪", "准备", "通用", 3, 16.0, "按服饰、摆件等成品形态选定绸缎底料并裁剪。", 0),
    ("上绷整形", "基础", "通用", 4, 10.0, "底料上绷绷平，校正经纬垂直度，保证绣面平整。", 0),
    ("配线染色", "基础", "通用", 5, 20.0, "依画稿分色配色，汉绣重色块对比，讲究「一色三变」。", 0),
    ("打底铺绣", "基础", "通用", 6, 48.0, "大面积平铺色块打底，铺满铺匀，奠定汉绣「花无正果」的浓艳基调。", 0),
    ("分色铺绣", "过渡", "通用", 7, 40.0, "色块之间分层过渡，采用掺针套针完成晕色衔接。", 0),
    ("勾线压针", "过渡", "通用", 8, 28.0, "以滚针、接针勾边压线，收束色块轮廓，突出「枝上生花」效果。", 0),
    ("服饰纹样绣制", "装饰", "服饰", 9, 96.0, "戏服、婚服上的龙凤、花卉纹样绣制，讲究对称与金线盘钉。", 1),
    ("人物开脸", "装饰", "人物", 9, 64.0, "人物绣像面部施针，体现汉绣人物绣的传神技艺。", 2),
    ("双面绣对针", "装饰", "双面绣", 9, 88.0, "双面绣正反同工，藏针对针，两面色彩纹样一致。", 3),
    ("装裱收尾", "收尾", "通用", 10, 20.0, "下绷整烫、装裱成轴或成衣，完成质检与档案著录。", 0),
]

# 工序著录元数据：使用工具与材料 / 操作要领 / 注意事项（按《非物质文化遗产数字化保护
# 数字资源采集和著录》要素设计，随工序档案进入 RAG 知识库）
PROCESS_META = {
    "绣前准备": (
        "绷架、绣绷、绣针（9–12 号）、顶针、剪刀、绸缎底料、各色蚕丝线、绣稿图纸。",
        "按绣稿清点丝线色号与用量，检查底料经纬与瑕疵；丝线按色系分组，规划每批绣制顺序，避免同色批次中断。",
        "丝线忌日晒与潮湿，底料存放需防折压；开工前确认针号与线粗匹配，过粗易起皱。",
    ),
    "画稿设计": (
        "宣纸/硫酸纸、铅笔、毛笔、墨、矿物颜料、直尺、圆规、分色标记笔。",
        "依纹样题材确定构图与主次，按成品尺寸等比例放大；用分色标记标出每色块的针法与丝理走向。",
        "纹样须符合汉绣「花无正果、枝上生花」的构图传统；描稿线条需清晰，避免上绷后走形。",
    ),
    "选料裁剪": (
        "绸缎、棉布、剪刀、划粉、直尺、熨斗、锁边线。",
        "按成品形态（戏服、摆件）预留包边与上绷余量；顺经向裁剪，避免斜裁导致变形。",
        "深色底料易褪色，先做固色处理；裁剪边缘需锁边防脱丝。",
    ),
    "上绷整形": (
        "木绷架、绷布、绳索或钉枪、木槌、直角尺。",
        "底料经纬对齐绷框，四边拉力均匀，先固定各边中点再向四角展开；以直角尺校正，保证绣面平整不歪斜。",
        "拉力过紧易使底料撕裂，过松则起皱跑针；上绷后静置观察是否回弹。",
    ),
    "配线染色": (
        "蚕丝线、植物与矿物染料、染锅、温度计、晾线架。",
        "依画稿分色，按「一色三变」由深至浅染制同色系丝线，记录配比、温度与时间以便复现。",
        "同批丝线须一次染毕，避免色差；固色后阴干，不可暴晒。",
    ),
    "打底铺绣": (
        "绣针、丝线、绷架、顶针。",
        "以大面平针、铺绒针平铺底色块，针脚均匀、丝理一致，先铺主色再补辅色。",
        "铺底不宜过厚，以免后续套色起鼓；换色时藏好线头。",
    ),
    "分色铺绣": (
        "绣针、多色丝线、绷架、配色卡。",
        "色块交界处用套针、掺针分层过渡，由深到浅逐层套入，做到晕色自然无台阶。",
        "过渡区针距要渐密，避免出现硬边；同色系至少铺三层。",
    ),
    "勾线压针": (
        "绣针、金线或丝线、绷架。",
        "以滚针、接针沿色块轮廓勾边压线，线条连贯圆转，收束轮廓后检查边缘是否齐整。",
        "勾线不可压住过渡区；金线勾边需用钉线固定，防止起翘。",
    ),
    "服饰纹样绣制": (
        "绣针、金线、盘线、钉线、绷架。",
        "戏服、婚服龙凤花卉纹样按对称布局绣制，主体纹样先盘金后填色，注意左右镜像一致。",
        "金线盘绕力度均匀，钉线间距不超过 3 毫米；成衣部位需预留缝份。",
    ),
    "人物开脸": (
        "细绣针（12 号以上）、肉色系丝线、绷架、放大镜。",
        "面部由额至颊分层施针，眉眼口鼻用极细线勾画，先定五官位置再层层晕色。",
        "开脸针脚须顺肌肉走向，切忌反复拆绣导致底料起毛；表情以传神为要。",
    ),
    "双面绣对针": (
        "双面绷、细绣针、同色双份丝线。",
        "正反两面同时起针，藏针于夹层，针脚互为镜像，两面纹样与色彩完全一致。",
        "起收针必须藏净线头，中途不可打结，以防正反面露出线痕。",
    ),
    "装裱收尾": (
        "熨斗、装裱板、绫绢、胶膜、卷轴或成衣辅料、影像采集设备。",
        "下绷后低温整烫定型，按成品形式装裱成轴或成衣，最后质检并完成档案著录与影像采集。",
        "整烫须隔布低温，防止丝线压扁失去光泽；装裱前确认绣面无污渍与跳线。",
    ),
}

# 27 种针法
NEEDLES = [
    ("平针", "基础针法", 1, "最基础的针法，针脚平直均匀，用于大面积铺绣。"),
    ("齐针", "基础针法", 1, "针脚齐整排列，边缘平齐，适合色块边缘。"),
    ("套针", "晕色针法", 3, "后针套前针，分层套色，是汉绣晕色的主要针法。"),
    ("抢针", "晕色针法", 3, "分批抢进，一批压一批，形成阶梯式色彩过渡。"),
    ("掺针", "晕色针法", 2, "长短掺错，掺色自然，用于花瓣渐变。"),
    ("滚针", "勾线针法", 2, "线条如滚边，连贯圆转，用于勾轮廓线。"),
    ("接针", "勾线针法", 1, "后针接前针，接续成线，勾画长线条。"),
    ("打籽", "点缀针法", 2, "绕线成籽，粒粒饱满，用于花蕊点缀。"),
    ("乱针", "现代针法", 4, "纵横交错如织，表现光影层次。"),
    ("盘金", "金线针法", 4, "金线盘绕钉固，汉绣戏服龙纹的主要用针。"),
    ("钉金", "金线针法", 3, "以丝线钉住金线，勾勒金边轮廓。"),
    ("双面绣针", "特殊针法", 5, "藏针对针，正反两面同时成绣。"),
    ("施针", "写实针法", 4, "分层施毛，用于人物须发、鸟羽。"),
    ("旋针", "写实针法", 3, "顺物象结构旋转下针，表现纹理走向。"),
    ("虚实针", "写实针法", 4, "实针起虚针收，虚实相生表现蓬松质感。"),
    ("长短针", "基础针法", 2, "长短相间排列，边缘自然不生硬。"),
    ("松针", "装饰针法", 2, "针脚呈放射状，如松针铺展。"),
    ("刻鳞针", "装饰针法", 5, "鳞片层层覆盖，用于龙鳞鱼鳞。"),
    ("集套针", "装饰针法", 4, "套针聚集成圆形，用于圆花心。"),
    ("鸡毛针", "装饰针法", 3, "针脚如羽毛排列，绣制鸡禽羽翼。"),
    ("别针", "装饰针法", 2, "两针相别交错，形成几何纹路。"),
    ("锁绣", "传统针法", 3, "环环相扣如锁链，古代楚绣传统针法。"),
    ("辫子股针", "传统针法", 3, "锁绣变体，线迹如辫子股，古朴有力。"),
    ("网绣", "几何针法", 3, "经纬交织成网眼，填充几何纹样。"),
    ("戳纱", "几何针法", 3, "按纱眼数丝下针，点阵成纹。"),
    ("挑花", "几何针法", 2, "十字挑花，民间意味浓厚。"),
    ("铺绒", "基础针法", 2, "整幅铺绒平绣，底色饱满。"),
]

INHERITORS = [
    ("黄巧云", "女", "汉绣第四代传人·任氏一脉", "省级代表性传承人", "从艺四十余年，主攻戏服绣制，恢复盘金绣传统技艺，带徒三十余人。"),
    ("任明华", "男", "汉绣第四代传人·任氏一脉", "市级代表性传承人", "任氏家族后裔，整理汉绣针法图谱，主持社区汉绣传习班。"),
    ("李素珍", "女", "汉绣第三代传人·沈氏一脉", "省级代表性传承人", "擅长人物开脸与双面绣，作品多次参加全国非遗展演。"),
    ("陈绣云", "女", "汉绣第五代传人·任氏一脉", "区级代表性传承人", "青年传承人，探索汉绣与现代文创结合，开发双面绣摆件系列。"),
    ("王金凤", "女", "汉绣第四代传人·沈氏一脉", "市级代表性传承人", "主攻配线染色技艺，复原「一色三变」传统配色口诀。"),
]

MOTIFS = ["龙凤呈祥", "百鸟朝凤", "花开富贵", "鱼跃龙门", "松鹤延年", "麒麟送子",
          "缠枝莲纹", "云龙戏珠", "双凤朝阳", "喜鹊登梅", "鸳鸯戏水", "石榴多子"]
ERAS = ["清代", "民国", "现代"]
INHERITOR_NAMES = [t[0] for t in INHERITORS]
COLORS = ["朱红-金黄", "宝蓝-翠绿", "墨色-银灰", "大红-粉白"]

IMG_API = "https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image"


def gen_img(prompt: str, size: str = "square") -> str:
    """生成图片资源 URL（SDXL 文生图服务）"""
    return f"{IMG_API}?prompt={urllib.parse.quote(prompt)}&image_size={size}"


# 传承人肖像（工作纪实风格）
PHOTO_PROMPTS = [
    "Documentary portrait photo of a senior Chinese female embroidery artisan in her sixties, wearing dark traditional jacket, seated beside wooden embroidery frames in a craft workshop, warm natural window light, gentle expression",
    "Documentary portrait photo of a middle-aged Chinese embroidery artisan in his fifties in a traditional textile workshop, wearing work apron, sorting colorful silk threads, soft daylight",
    "Documentary portrait photo of an elderly Chinese female master artisan in her seventies with reading glasses doing fine embroidery, wooden studio background, warm tones",
    "Documentary portrait photo of a young Chinese female embroidery artisan in her thirties, working on embroidery hoop in a bright modern heritage studio, creative atmosphere",
    "Documentary portrait photo of a senior Chinese female artisan dyeing silk embroidery threads, colorful skeins of thread arranged around her, workshop environment, warm lighting",
]

# 纹样母题 → 刺绣纹样图 prompt（按年代追加风格词，同母题不同年代图不同）
MOTIF_PROMPTS = {
    "龙凤呈祥": "Traditional Chinese embroidery artwork, dragon and phoenix auspicious pattern, dragon and phoenix facing each other amid auspicious clouds, gold and red silk threads, ornate composition",
    "百鸟朝凤": "Traditional Chinese embroidery artwork, hundred birds paying homage to a phoenix, colorful birds among peony branches, vivid multicolor silk threads",
    "花开富贵": "Traditional Chinese embroidery artwork, blooming peony flowers symbolizing wealth and honor, layered petals, red pink and gold silk threads on fabric",
    "鱼跃龙门": "Traditional Chinese embroidery artwork, carp fish leaping over dragon gate waves, blue green water waves, dynamic composition, silk thread texture",
    "松鹤延年": "Traditional Chinese embroidery artwork, cranes among pine branches symbolizing longevity, green pine needles and white cranes, elegant composition",
    "麒麟送子": "Traditional Chinese embroidery artwork, mythical qilin creature carrying a child, auspicious folk pattern, red and gold silk threads",
    "缠枝莲纹": "Traditional Chinese embroidery artwork, interlocking lotus vine scroll pattern, symmetrical flowing branches with lotus flowers, blue and gold threads",
    "云龙戏珠": "Traditional Chinese embroidery artwork, coiled dragon playing with flaming pearl among swirling clouds, gold couched thread on deep fabric",
    "双凤朝阳": "Traditional Chinese embroidery artwork, twin phoenixes facing the rising sun, symmetric composition, red orange and gold silk threads",
    "喜鹊登梅": "Traditional Chinese embroidery artwork, magpies perching on plum blossom branches, black and white birds with red plum flowers, winter scene",
    "鸳鸯戏水": "Traditional Chinese embroidery artwork, mandarin duck couple swimming in lotus pond, colorful feathers, rippling water pattern",
    "石榴多子": "Traditional Chinese embroidery artwork, pomegranates bursting with seeds symbolizing fertility, red fruits and green leaves, folk auspicious pattern",
}

ERA_STYLE = {"清代": "Qing dynasty antique textile style", "民国": "Republican era vintage textile style", "现代": "contemporary embroidery art style"}

# 纹样母题 → 本地真实图例（backend/uploads/ 下已生成的刺绣纹样图）
MOTIF_IMAGES = {
    "龙凤呈祥": "pattern_longfengchengxiang.jpg",
    "百鸟朝凤": "pattern_bainiaochaofeng.jpg",
    "花开富贵": "pattern_huakaifugui.jpg",
    "鱼跃龙门": "pattern_yuyuelongmen.jpg",
    "松鹤延年": "pattern_songheynnian.jpg",
    "麒麟送子": "pattern_qilinsongzi.jpg",
    "缠枝莲纹": "pattern_chanzhilianwen.jpg",
    "云龙戏珠": "pattern_yunlongxizhu.jpg",
    "双凤朝阳": "pattern_shuangfengchaoyang.jpg",
    "喜鹊登梅": "pattern_xiquedengmei.jpg",
    "鸳鸯戏水": "pattern_yuanyangxishui.jpg",
    "石榴多子": "pattern_shiliduozi.jpg",
}


def motif_img(motif: str, era: str) -> str:
    base = MOTIF_PROMPTS.get(motif, MOTIF_PROMPTS["缠枝莲纹"])
    style = ERA_STYLE.get(era, ERA_STYLE["现代"])
    return gen_img(f"{base}, {style}")


# ★ 存量库补充纹样：云龙纹著录（工艺讲究长文本随纹样档案进入 RAG 知识库，
#   支撑「龙纹在汉绣纹样里有什么讲究」类问答命中）
DRAGON_CRAFT_TEXT = (
    "宝蓝缎底配盘金线，辅以朱红、月白丝线点缀云纹。"
    "汉绣云龙纹以盘金绣为主要技法：以捻金线依画稿盘出龙形轮廓，再以丝线短针钉固，"
    "讲究「盘曲不断、龙气贯通」，转折处暗渡套针，忌金线生硬断节。"
    "龙形必作五爪，取「五爪为龙、四爪为蟒」的等级之别，象征至尊无上，"
    "故五爪指节皆以打籽针收珠，粒粒饱满分明。"
    "龙鳞以刻鳞针分层绣制：先以金线压出鳞廓，再以抢针分深浅三层退晕，"
    "鳞片层层叠压、疏密随龙势起伏，最见绣工功夫。"
    "龙纹又常与凤凰纹样对绣，构成「龙凤呈祥」的组合传统，"
    "龙腾凤舞、金红相映，是汉绣婚服与戏服中最尊贵的题材。"
)

DRAGON_PATTERN = {
    "name": "云龙纹样（清代）",
    "motif": "云龙纹",
    "era": "清代",
    "size_spec": "88cm × 52cm",
    "color_scheme": DRAGON_CRAFT_TEXT,
    "image_url": "/uploads/seed_image_03.jpg",
}


def backfill_images(db: Session) -> None:
    """回填缺失的传承人性别、照片与工序分支组内序号（幂等）。
    照片仅回填 uploads/ 下真实存在的本地上传文件（上传入口：POST /api/system/upload-photo）。"""
    changed = False
    uploads_dir = Path(__file__).resolve().parent.parent / "uploads"
    gender_map = {name: gender for name, gender, *_ in INHERITORS}
    # ★ 传承人照片回填：photo_url 为空或引用文件已丢失时，改挂 uploads/ 下已上传的肖像文件
    photo_map = {
        "黄巧云": "inh_huangqiaoyun.jpg",
        "任明华": "inh_renminghua.jpg",
        "李素珍": "inh_lisuzhen.jpg",
        "陈绣云": "inh_chenxiuyun.jpg",
        "王金凤": "inh_wangjinfeng.jpg",
    }
    inheritors = db.query(Inheritor).all()
    used_files = {(it.photo_url or "").rsplit("/", 1)[-1]
                  for it in inheritors if it.photo_url}
    for it in inheritors:
        if not it.gender and it.name in gender_map:
            it.gender = gender_map[it.name]
            changed = True
        if it.name in photo_map:
            cur_file = (it.photo_url or "").rsplit("/", 1)[-1]
            if cur_file and (uploads_dir / cur_file).exists():
                continue  # 已引用真实存在的图片文件，不覆盖
            fname = photo_map[it.name]
            if fname not in used_files and (uploads_dir / fname).exists():
                it.photo_url = f"/uploads/{fname}"
                used_files.add(fname)
                changed = True
    # 回填工序分支组内序号：同 seq_order 的非通用分支按 服饰→人物→双面绣 顺序编号
    branch_order = {"服饰": 1, "人物": 2, "双面绣": 3}
    for pro in db.query(CraftProcess).filter(CraftProcess.branch != "通用").all():
        if not pro.sub_seq and pro.branch in branch_order:
            pro.sub_seq = branch_order[pro.branch]
            changed = True
    if changed:
        db.commit()
        logger.info("已回填传承人性别与工序分支序号")


def seed(db: Session) -> None:
    if db.query(User).count() == 0:
        db.add(User(username="admin", real_name="系统管理员", role="admin",
                    password_hash=hash_password("admin123")))
        db.add(User(username="editor", real_name="档案著录员", role="editor",
                    password_hash=hash_password("editor123")))
        db.add(User(username="viewer", real_name="普通访客", role="viewer",
                    password_hash=hash_password("viewer123")))
        db.commit()
        logger.info("已创建默认账号 admin/admin123、editor/editor123、viewer/viewer123")
    elif not db.query(User).filter(User.username == "viewer").first():
        db.add(User(username="viewer", real_name="普通访客", role="viewer",
                    password_hash=hash_password("viewer123")))
        db.commit()
        logger.info("已补充访客账号 viewer/viewer123")

    if db.query(Inheritor).count() == 0:
        for i, (name, gender, lineage, title, bio) in enumerate(INHERITORS, 1):
            db.add(Inheritor(code=f"HX-CR-{i:03d}", name=name, gender=gender,
                             lineage=lineage, title=title, bio=bio))
        db.commit()

    inheritors = db.query(Inheritor).all()

    if db.query(CraftProcess).count() == 0:
        for i, (name, category, branch, seq, hours, desc, sub) in enumerate(PROCESSES, 1):
            meta = PROCESS_META.get(name, ("", "", ""))
            db.add(CraftProcess(
                code=f"HX-GX-{i:03d}", name=name, category=category, branch=branch,
                seq_order=seq, sub_seq=sub, est_hours=hours, description=desc,
                tools_materials=meta[0], operation_points=meta[1], notes=meta[2],
                recorder_id=inheritors[i % len(inheritors)].id,
                status=2 if i <= 8 else 1,
            ))
        db.commit()

    # ★ 存量库幂等补齐：为历史工序档案回填工具与材料/操作要领/注意事项
    filled = 0
    for p in db.query(CraftProcess).all():
        meta = PROCESS_META.get(p.name)
        if not meta:
            continue
        changed = False
        for attr, val in zip(("tools_materials", "operation_points", "notes"), meta):
            if not (getattr(p, attr) or "").strip() and val:
                setattr(p, attr, val)
                changed = True
        if changed:
            filled += 1
    if filled:
        db.commit()
        logger.info("已补齐 %d 道工序的工具材料/操作要领/注意事项著录", filled)

    if db.query(NeedleTechnique).count() == 0:
        for i, (name, ntype, diff, desc) in enumerate(NEEDLES, 1):
            db.add(NeedleTechnique(code=f"HX-ZF-{i:03d}", name=name, type=ntype,
                                   difficulty=diff, stitch_desc=desc,
                                   status=2 if i <= 20 else 1))
        db.commit()

    if db.query(Pattern).count() == 0:
        # 生成 186 组纹样（与原型统计基数一致）
        idx = 0
        for round_no in range(16):
            for motif in MOTIFS:
                idx += 1
                if idx > 186:
                    break
                era = ERAS[idx % 3]
                db.add(Pattern(
                    code=f"HX-WY-{idx:03d}",
                    name=f"{motif}纹样（{era}）",
                    motif=motif, era=era,
                    size_spec=f"{20 + idx % 30}cm × {15 + idx % 25}cm",
                    color_scheme=COLORS[idx % 4],
                    image_url=f"/uploads/{MOTIF_IMAGES.get(motif, 'pattern_chanzhilianwen.jpg')}",
                    status=2 if idx % 3 else (1 if idx % 2 else 0),
                ))
        db.commit()

    # ★ 存量库幂等补充：云龙纹纹样（与 viewer 账号补建同模式；编号按现有最大序号顺延）
    if not db.query(Pattern).filter(Pattern.motif == DRAGON_PATTERN["motif"]).first():
        max_no = 0
        for (code,) in db.query(Pattern.code).filter(Pattern.code.like("HX-WY-%")).all():
            if not code:
                continue
            try:
                max_no = max(max_no, int(code.rsplit("-", 1)[-1]))
            except (TypeError, ValueError):
                continue
        dragon_code = f"HX-WY-{max_no + 1:03d}"
        db.add(Pattern(code=dragon_code, status=2, **DRAGON_PATTERN))
        db.commit()
        logger.info("已补充龙纹纹样 %s（云龙纹，著录盘金五爪工艺讲究）", dragon_code)

    if db.query(ProcessNeedle).count() == 0:
        needles = db.query(NeedleTechnique).all()
        processes = db.query(CraftProcess).order_by(CraftProcess.seq_order).all()
        # 打底/分色/勾线/装饰类工序关联多种针法
        for pi, p in enumerate(processes):
            for ni in range(pi % 5, len(needles), 5):
                db.add(ProcessNeedle(process_id=p.id, needle_id=needles[ni].id,
                                     weight=1 + ni % 3))
        db.commit()

    if db.query(NeedlePattern).count() == 0:
        needles = db.query(NeedleTechnique).all()
        patterns = db.query(Pattern).limit(60).all()
        for i, n in enumerate(needles):
            for j in range(3):
                p = patterns[(i * 3 + j) % len(patterns)]
                db.add(NeedlePattern(needle_id=n.id, pattern_id=p.id,
                                     note=f"{n.name}适用于{p.motif}题材"))
        db.commit()

    if db.query(MediaResource).count() == 0:
        processes = db.query(CraftProcess).order_by(CraftProcess.seq_order).all()
        media_spec = [
            ("video", 4, "传承人示范：{}完整流程", "1920×1080", "Sony FX3", 1800.0),
            ("video", 2, "4K特写：{}针法演示", "3840×2160", "Sony FX3", 900.0),
            ("image", 3, "{}工位现场记录", "6000×4000", "Canon R5", 0),
            ("oral", 2, "口述历史：{}技艺记忆", "", "Zoom H6", 3600.0),
        ]
        idx = 0
        video_files = ["seed_video_01.mp4", "seed_video_02.mp4", "seed_video_03.mp4"]
        image_files = ["seed_image_01.jpg", "seed_image_02.jpg", "seed_image_03.jpg"]
        oral_files = ["oral_audio_01.wav", "oral_audio_02.wav"]
        # 种子视频实际时长（秒），元数据与文件保持一致
        VIDEO_DURATION = {"seed_video_01.mp4": 18.1, "seed_video_02.mp4": 28.2, "seed_video_03.mp4": 28.4}
        # 口述音频实际时长（秒）与实录文本（与 uploads/ 下合成音频逐字一致）
        ORAL_AUDIO = {
            "oral_audio_01.wav": (32.0, "我十六岁跟随师傅学徒，先学的就是认线配色。"
                                         "双面绣讲究正反同工，一面绣龙一面绣凤，藏针对针，两面都要平整服帖。"
                                         "对针的时候手要稳、心要静，针脚藏得干净，翻过来才看不出接口。"
                                         "一幅双面绣，少说也要绣上个把月，急不得。"),
            "oral_audio_02.wav": (30.7, "绣片从绷子上下来，还不能算完工。"
                                         "装裱先要熨烫平整，衬纸要选得干净，边口要收得严密。"
                                         "汉绣的戏服讲究包边盘金，收尾这道工序最见功夫，金线接头藏得好，穿在台上才光彩。"
                                         "老师傅常说，三分绣、七分裱，就是这个道理。"),
        }

        def _oral_sentences(text):
            parts, buf = [], ""
            for ch in text:
                buf += ch
                if ch in "。！？":
                    parts.append(buf.strip())
                    buf = ""
            if buf.strip():
                parts.append(buf.strip())
            return [s for s in parts if s]

        oral_seeded = []
        for mtype, count, title_tpl, res, device, dur in media_spec:
            for i in range(count):
                idx += 1
                proc = processes[idx % len(processes)]
                fname = ""
                fsize = 0
                if mtype == "video":
                    fname = video_files[idx % len(video_files)]
                elif mtype == "image":
                    fname = image_files[idx % len(image_files)]
                elif mtype == "oral":
                    fname = oral_files[idx % len(oral_files)]
                fp = Path(__file__).resolve().parent.parent / "uploads" / fname
                if fname and fp.exists():
                    fsize = fp.stat().st_size
                real_dur = dur
                if mtype == "video":
                    real_dur = VIDEO_DURATION.get(fname, dur)
                elif mtype == "oral" and fname in ORAL_AUDIO:
                    real_dur = ORAL_AUDIO[fname][0]
                oral_text = ""
                if mtype == "oral":
                    oral_text = ORAL_AUDIO.get(fname, (0, ""))[1]
                m_obj = MediaResource(
                    code=f"HX-MT-{idx:03d}",
                    title=title_tpl.format(proc.name),
                    media_type=mtype, duration=real_dur,
                    resolution=res, device=device,
                    shot_date=None, process_id=proc.id, uploader_id=1,
                    status=1,
                    filename=fname, filesize=fsize,
                    oral_text=oral_text,
                    tags=proc.category,
                )
                db.add(m_obj)
                if mtype == "oral":
                    oral_seeded.append(m_obj)
        # 先 flush 拿到 media 自增 ID，再写口述分句（否则 media_id 为 None）
        db.flush()
        # 口述分句种子（按字符占比估算起止时间，支撑前端音文联动）
        for m_obj in oral_seeded:
            _, text = ORAL_AUDIO.get(m_obj.filename, (0, m_obj.oral_text or ""))
            sents = _oral_sentences(text)
            total_chars = sum(len(s) for s in sents) or 1
            t = 0.0
            for seq_i, s in enumerate(sents, 1):
                span = m_obj.duration * len(s) / total_chars
                db.add(OralTranscript(media_id=m_obj.id, seq=seq_i,
                                      start_sec=round(t, 2), end_sec=round(t + span, 2), text=s))
                t += span
        db.commit()

    if db.query(OperationLog).count() == 0:
        db.add(OperationLog(username="admin", action="seed", detail="系统初始化种子数据",
                            ip="127.0.0.1"))
        db.commit()
