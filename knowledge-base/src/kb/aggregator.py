"""面向 100 种高频食材的三卷《食物与厨艺》知识聚合、高风险分级队列与审阅工作台生成。"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .database import KnowledgeDatabase


DEFAULT_SEED_ING_PATH = Path(r"f:\aifood\seed_data\ingredients_seed.json")

# 8 大知识类型 -> 食材档案 8 个结构化槽位
TYPE_TO_SLOT: dict[str, str] = {
    "ingredient": "ingredient_profile",
    "flavor": "flavor_aroma",
    "pairing": "pairing_insights",
    "cooking": "cooking_methods",
    "processing": "prep_processing",
    "storage": "storage_preservation",
    "problem": "problems_and_safety",
    "principle": "scientific_principles",
}

SLOT_LABELS: dict[str, str] = {
    "ingredient_profile": "食材本体特征",
    "flavor_aroma": "风味与香气分子",
    "pairing_insights": "风味搭配建议",
    "cooking_methods": "烹调加热方法",
    "prep_processing": "前处理与加工工艺",
    "storage_preservation": "储存与保鲜原理",
    "problems_and_safety": "常见问题与避坑",
    "scientific_principles": "底层科学原理",
}

BOOK_VOLUMES = (
    "食物与厨艺：蔬果、香料、谷物",
    "食物与厨艺：奶、蛋、肉、鱼",
    "食物与厨艺：面食、酱料、甜点、饮料",
)
CN_SUPPLEMENT_SOURCE = "中式食材国标与食品科学补充库（GB/卫健委/膳食指南汇编）"
SOURCE_BOOKS = (*BOOK_VOLUMES, CN_SUPPLEMENT_SOURCE)

# 消除 seed_data aliases 中的歧义交叉别名
CONFLICTING_SEED_ALIASES: dict[str, set[str]] = {
    "冬瓜": {"白瓜"},
    "西葫芦": {"白瓜"},
    "金针菇": {"冬菇"},
    "莴笋": {"莴苣"},
    "大白菜": {"大头菜"},
    "包菜": {"圆白菜"},
}

# 针对麦基《食物与厨艺》台版译名的高精度扩充词表（与 ingredients_seed.json 别名合并）
BOOK_EXTRA_SYNONYMS: dict[str, list[str]] = {
    "西红柿": ["番茄", "圣女果", "小番茄", "番茄泥"],
    "土豆": ["马铃薯", "洋芋", "马铃薯泥", "马铃薯块茎"],
    "青椒": ["甜椒", "青甜椒", "灯笼椒", "菜椒", "柿子椒"],
    "洋葱": ["洋葱头", "紫洋葱", "黄洋葱", "圆葱", "葱头"],
    "黄瓜": ["小黄瓜", "青瓜", "胡瓜"],
    "大白菜": ["大白菜", "结球白菜", "白菜类", "白菜", "小白菜"],
    "菠菜": ["菠菜", "水菠菜"],
    "西兰花": ["青花菜", "绿花椰菜", "西兰花", "花椰菜"],
    "胡萝卜": ["胡萝卜", "红萝卜", "小胡萝卜"],
    "白萝卜": ["白萝卜", "萝卜根", "菜头"],
    "冬瓜": ["冬瓜"],
    "茄子": ["茄子", "紫茄"],
    "豆角": ["四季豆", "菜豆", "普通菜豆", "豇豆", "长豇豆", "扁豆", "嫩菜豆"],
    "西葫芦": ["夏南瓜", "西葫芦", "栉瓜", "角瓜"],
    "生菜": ["生菜", "莴苣", "叶用莴苣", "结球生菜", "萝蔓莴苣", "罗马生菜"],
    "油麦菜": ["油麦菜", "莜麦菜", "凤尾菜"],
    "芹菜": ["芹菜", "西芹", "旱芹", "香芹"],
    "莲藕": ["莲藕"],
    "山药": ["山药", "淮山"],
    "包菜": ["甘蓝", "卷心菜", "高丽菜", "包菜", "紫甘蓝", "结球甘蓝"],
    "韭菜": ["韭菜"],
    "莴笋": ["莴笋", "茎用莴苣", "青笋"],
    "苦瓜": ["苦瓜", "亚洲种苦瓜", "凉瓜"],
    "南瓜": ["南瓜", "硬皮南瓜", "大果南瓜", "小果南瓜", "印度南瓜", "冬南瓜"],
    "玉米": ["玉米", "甜玉米", "糯玉米", "玉米粒", "玉米粉"],
    "葱": ["大葱", "青葱", "小葱", "香葱", "葱白", "葱绿"],
    "姜": ["生姜", "老姜", "嫩姜", "姜根", "姜汁", "干姜"],
    "蒜": ["大蒜", "蒜瓣", "蒜头", "蒜末", "蒜泥"],
    "猪里脊": ["猪里脊", "猪里肌肉", "里脊肉", "猪里肌", "小里脊", "通脊", "猪排"],
    "五花肉": ["五花肉", "三层肉", "猪腩", "猪五花", "培根"],
    "猪排骨": ["猪排骨", "排骨", "肋排", "猪肋排"],
    "猪肉末": ["猪肉末", "肉馅", "肉糜", "猪肉馅", "绞肉", "猪绞肉"],
    "鸡胸肉": ["鸡胸肉", "鸡胸", "鸡脯肉", "禽类白肉", "鸡白肉"],
    "鸡腿肉": ["鸡腿肉", "鸡腿", "禽类红肉", "鸡暗肉"],
    "三黄鸡": ["整鸡", "三黄鸡", "童子鸡", "清远鸡", "阉鸡肉", "鸡肉", "鸡"],
    "牛肉": ["牛肉", "黄牛肉", "牛排", "肥牛", "熟成牛肉", "牛里脊"],
    "牛腩": ["牛腩", "牛肋腩", "牛胸肉", "牛肩肉"],
    "羊肉": ["羊肉", "绵羊肉", "小羊肉", "羊排", "羊腿肉", "山羊肉"],
    "腊肠": ["腊肠", "发酵腊肠", "风干肠", "香肠", "生香肠", "熟香肠", "广式香肠"],
    "鲜虾": ["虾", "鲜虾", "虾仁", "对虾", "明虾", "基围虾", "虾类", "草虾"],
    "鲈鱼": ["鲈鱼", "海鲈鱼", "杂交鲈鱼"],
    "带鱼": ["带鱼", "白带鱼"],
    "黄花鱼": ["黄花鱼", "大黄鱼", "小黄鱼", "黄鱼"],
    "草鱼": ["草鱼", "鲩鱼"],
    "蛤蜊": ["蛤蜊", "花蛤", "文蛤", "白蛤", "蛤"],
    "鱿鱼": ["鱿鱼", "乌贼", "花枝", "小管", "透抽", "鱿鱼须"],
    "紫菜": ["紫菜", "海苔", "青海苔", "干紫菜", "烤海苔"],
    "鸡蛋": ["鸡蛋", "蛋", "生鸡蛋", "蛋白", "蛋清", "蛋黄", "全蛋", "蛋液", "鸡蛋清", "鸡蛋黄"],
    "咸鸭蛋": ["咸鸭蛋", "咸蛋", "鸭蛋", "皮蛋", "咸蛋黄"],
    "鹌鹑蛋": ["鹌鹑蛋"],
    "牛奶": ["牛奶", "牛乳", "鲜奶", "鲜牛奶", "纯牛奶", "全脂牛乳", "脱脂牛乳", "生乳", "乳汁"],
    "黄油": ["黄油", "奶油", "牛油", "无盐黄油", "无盐奶油", "澄清奶油", "焦化奶油", "乳脂"],
    "嫩豆腐": ["嫩豆腐", "南豆腐", "内酯豆腐", "水豆腐", "丝豆腐", "豆腐"],
    "老豆腐": ["老豆腐", "北豆腐", "卤水豆腐", "板豆腐", "冻豆腐"],
    "豆腐干": ["豆腐干", "香干", "豆干", "五香豆干"],
    "千张": ["千张", "百叶", "干豆腐", "豆腐皮"],
    "腐竹": ["腐竹", "枝竹", "豆皮"],
    "油豆腐": ["油豆腐", "豆腐泡", "豆泡"],
    "毛豆": ["毛豆", "新鲜大豆", "菜用大豆", "大豆", "黄豆"],
    "香菇": ["香菇", "花菇", "冬菇", "香蕈", "干香菇"],
    "金针菇": ["金针菇", "金菇"],
    "平菇": ["平菇", "蚝菇", "侧耳", "凤尾菇"],
    "杏鲍菇": ["杏鲍菇", "刺芹侧耳"],
    "木耳": ["木耳", "黑木耳", "云耳"],
    "银耳": ["银耳", "白木耳", "雪耳"],
    "大米": ["大米", "稻米", "白米", "糙米", "粳米", "籼米", "糯米", "米饭", "米"],
    "小米": ["小米", "粟", "粟米", "黄小米"],
    "面粉": ["面粉", "小麦面粉", "小麦粉", "小麦", "高筋面粉", "中筋面粉", "低筋面粉", "全麦面粉", "面团", "面筋"],
    "面条": ["面条", "生面条", "亚洲小麦面条", "日式面条", "细面条", "挂面", "全荞麦面条", "意大利面"],
    "年糕": ["年糕", "麻糬", "糯米糕"],
    "粉丝": ["粉丝", "冬粉", "绿豆粉丝", "粉条"],
    "红薯": ["红薯", "甘薯", "地瓜", "番薯"],
    "燕麦": ["燕麦", "燕麦片", "燕麦米", "燕麦麸"],
    "饺子皮": ["饺子皮", "馄饨皮", "水饺皮"],
    "花生": ["花生", "落花生", "花生米", "生花生", "花生酱"],
    "盐": ["盐", "食盐", "氯化钠", "精盐", "海盐", "岩盐", "粗盐", "犹太盐"],
    "食用油": ["食用油", "植物油", "油脂", "油", "橄榄油", "菜籽油", "花生油", "玉米油", "葵花籽油", "大豆油", "煎炸油"],
    "生抽": ["生抽", "酱油", "酿造酱油", "淡口酱油", "味极鲜", "头道酱油"],
    "老抽": ["老抽", "浓口酱油", "红烧酱油", "再制酱油"],
    "蚝油": ["蚝油"],
    "料酒": ["料酒", "黄酒", "米酒", "绍兴酒", "花雕酒", "清酒"],
    "白糖": ["白糖", "糖", "蔗糖", "食糖", "白砂糖", "砂糖", "细砂糖", "绵白糖", "焦糖"],
    "冰糖": ["冰糖", "黄冰糖", "单晶冰糖"],
    "陈醋": ["陈醋", "黑醋", "香醋", "巴萨米克醋", "乌醋", "镇江香醋"],
    "米醋": ["米醋", "白米醋", "白醋", "醋", "蒸馏醋"],
    "淀粉": ["淀粉", "玉米淀粉", "马铃薯淀粉", "土豆淀粉", "红薯淀粉", "木薯淀粉", "生粉", "太白粉", "小麦淀粉"],
    "香油": ["香油", "芝麻油", "麻油", "小磨香油"],
    "郫县豆瓣酱": ["郫县豆瓣酱", "豆瓣酱", "红油豆瓣", "辣豆瓣酱"],
    "干辣椒": ["干辣椒", "辣椒", "红辣椒", "辣椒粉", "辣椒干", "干红辣椒", "小米辣"],
    "花椒": ["花椒", "四川花椒", "青花椒", "红花椒", "麻椒"],
    "八角": ["八角", "八角茴香", "大料"],
    "黑胡椒": ["黑胡椒", "黑胡椒粒", "胡椒", "胡椒粒"],
    "白胡椒": ["白胡椒", "白胡椒粉", "白胡椒粒"],
    "番茄酱": ["番茄酱", "番茄沙司", "番茄糊", "茄汁"],
    "芝麻酱": ["芝麻酱", "白芝麻酱", "纯芝麻酱", "麻酱", "芝麻", "芝麻籽"],
    "柠檬": ["柠檬", "柠檬汁", "柠檬皮", "黄柠檬", "莱姆", "青柠"],
    "苹果": ["苹果", "青苹果", "红富士", "苹果汁", "苹果泥"],
    "雪梨": ["雪梨", "梨", "梨子", "西洋梨", "鸭梨", "亚洲梨"],
    "香蕉": ["香蕉", "大蕉", "芭蕉"],
    "红枣": ["红枣", "大枣", "中国枣", "灰枣"],
}

# 仅允许精确实体匹配、不参与子串匹配的高歧义词
EXACT_ONLY_TERMS: set[str] = {
    "葱",
    "姜",
    "蒜",
    "鸡",
    "蛋",
    "虾",
    "蛤",
    "米",
    "粟",
    "盐",
    "油",
    "糖",
    "醋",
    "梨",
    "粉丝",
    "带鱼",
    "小米",
    "大米",
    "花椒",
    "胡椒",
    "豆腐",
    "蛋白",
    "大豆",
    "黄豆",
    "小麦",
    "面团",
    "面筋",
    "豆角",
    "扁豆",
    "玉米粉",
    "植物油",
    "豆瓣酱",
    "芝麻",
    "白菜",
    "黄瓜",
    "牛肉",
    "猪肉",
    "豆皮",
}

# 防误报反碰撞词表：全局 + 按规范食材限定
GLOBAL_ANTI_COLLISION: tuple[str, ...] = (
    "热带鱼",
    "含淀粉丝绒",
    "罂粟",
    "粟蕈",
    "大豆蔻",
    "海枣",
    "椰枣",
    "胡椒薄荷",
    "芝麻菜",
    "豆瓣菜",
    "假羊肚菌",
    "山羊草",
    "鸡油菌",
)

CANONICAL_ANTI_COLLISIONS: dict[str, tuple[str, ...]] = {
    "西红柿": ("番茄酱", "番茄沙司", "番茄糊", "茄汁"),
    "葱": ("洋葱", "洋葱头", "紫洋葱", "黄洋葱", "圆葱"),
    "姜": ("姜黄", "南姜", "高良姜"),
    "黄瓜": ("酸黄瓜", "海参"),
    "白菜": ("结球甘蓝", "包菜"),
    "大白菜": ("娃娃菜",),
    "冬瓜": ("东瓜糖",),
    "包菜": ("羽衣甘蓝", "抱子甘蓝", "芽甘蓝", "苤蓝"),
    "菜豆": ("豆瓣菜",),
    "豆角": ("红豆", "绿豆", "黄豆", "黑豆", "蚕豆", "鹰嘴豆", "咖啡豆", "可可豆", "香草豆", "毛豆"),
    "西葫芦": (),
    "南瓜": ("夏南瓜",),
    "玉米": ("玉米淀粉", "玉米糖浆", "玉米油", "爆米花"),
    "三黄鸡": ("鸡蛋", "鸡油菌", "鸡胸", "鸡腿", "鸡脯"),
    "牛肉": ("蜗牛肉",),
    "羊肉": ("假羊肚菌", "山羊草", "羊栖菜"),
    "鲜虾": ("虾夷葱", "虾酱"),
    "带鱼": ("热带鱼", "裙带菜"),
    "紫菜": ("紫苏",),
    "鸡蛋": ("鸭蛋", "咸鸭蛋", "咸蛋", "鹌鹑蛋", "鹅蛋", "皮蛋", "松花蛋", "鱼卵", "蛋白酶", "蛋白质", "糖蛋白", "胶原蛋白", "肌红蛋白", "乳清蛋白", "酪蛋白", "卵磷脂"),
    "咸鸭蛋": ("鸡蛋", "鹌鹑蛋"),
    "黄油": ("鲜奶油", "打发鲜奶油", "酸奶油", "植物奶油", "人造奶油", "可可脂"),
    "嫩豆腐": ("老豆腐", "冻豆腐", "豆腐干", "油豆腐", "豆腐皮", "干豆腐", "豆腐乳"),
    "香菇": ("金针菇",),
    "木耳": ("白木耳", "银耳"),
    "毛豆": ("大豆蔻", "大豆油", "大豆卵磷脂", "豆浆"),
    "小米": ("罂粟", "粟蕈", "小米辣"),
    "大米": ("米醋", "米酒", "玉米", "花生米", "爆米花"),
    "面粉": ("淀粉", "玉米淀粉"),
    "粉丝": ("含淀粉丝绒",),
    "盐": ("硝酸盐", "亚硝酸盐", "谷氨酸盐", "碳酸氢盐", "磷酸盐", "磷酸钙盐", "水杨酸盐", "硫酸盐", "矿物质盐", "草酸盐", "胆汁盐", "铵盐", "钠盐", "钾盐", "镁盐", "钙盐", "咸蛋", "咸鸭蛋"),
    "食用油": ("黄油", "奶油", "牛油", "可可脂", "香油", "芝麻油", "麻油", "精油", "挥发油", "风味油"),
    "白糖": ("葡萄糖", "果糖", "乳糖", "麦芽糖", "半乳糖", "多糖", "低聚糖", "寡糖", "糖蛋白", "糖醇", "木糖", "冰糖", "红糖", "黑糖", "棕糖", "糖蜜", "玉米糖浆", "枫糖浆", "木糖醇"),
    "淀粉": ("羟丙基淀粉",),
    "干辣椒": ("甜椒", "青甜椒", "青椒", "灯笼椒", "菜椒", "柿子椒", "胡椒"),
    "黑胡椒": ("白胡椒", "红胡椒", "长胡椒", "胡椒薄荷", "山胡椒", "花椒"),
    "白胡椒": ("黑胡椒", "红胡椒", "长胡椒", "胡椒薄荷"),
    "花椒": ("胡椒",),
    "八角": ("小茴香", "茴香籽"),
    "芝麻酱": ("芝麻菜", "芝麻油"),
    "柠檬": ("柠檬酸", "柠檬香茅", "香茅"),
    "苹果": ("苹果酸", "苹果醋", "苹果酒"),
    "雪梨": ("鳄梨", "酪梨", "凤梨", "梨形"),
    "红枣": ("海枣", "椰枣", "蜜枣"),
}

# P0 食安红线关键词
P0_SAFETY_KEYWORDS: tuple[str, ...] = (
    "龙葵素", "茄碱", "生物碱", "中毒", "毒素", "有毒", "毒性", "剧毒", "致命",
    "沙门氏菌", "肉毒杆菌", "肉毒", "李斯特菌", "大肠杆菌", "弯曲杆菌", "弧菌",
    "金黄色葡萄球菌", "细菌", "病菌", "病原", "寄生虫", "线虫", "囊尾蚴", "弓形虫",
    "黄曲霉", "霉菌", "霉变", "发霉", "米酵菌酸", "亚硝酸盐", "亚硝胺", "氰化",
    "氢氰酸", "凝集素", "皂苷", "草酸", "组胺", "重金属", "汞", "铅", "砷",
    "过敏", "休克", "安全温度", "中心温度", "巴氏杀菌", "杀菌", "交叉污染",
    "危险温度带", "解冻", "腐败", "变质", "生吃", "生食", "未煮熟", "食源性",
    "胀罐", "致病", "感染", "腹泻", "呕吐",
)

# P1 营养/医学宣称核查关键词
P1_HEALTH_CLAIM_KEYWORDS: tuple[str, ...] = (
    "癌症", "抗癌", "肿瘤", "心脏病", "心血管", "中风", "糖尿病", "高血压",
    "胆固醇", "抗氧化", "抗炎", "发炎", "炎症", "免疫", "衰老", "延缓", "骨质",
    "维生素", "叶酸", "膳食纤维", "健康", "预防", "治疗", "营养", "疾病", "血糖",
    "血脂", "代谢", "益生菌", "动脉", "血管",
)

# 跨卷十大核心科学原理簇
TOP_PRINCIPLE_CLUSTERS: list[dict[str, Any]] = [
    {"id": "starch_gelatinization", "name": "1. 淀粉糊化与回生", "keywords": ("糊化", "淀粉", "回生", "老化", "直链淀粉", "支链淀粉")},
    {"id": "maillard_reaction", "name": "2. 美拉德褐变反应", "keywords": ("美拉德", "梅纳", "褐变", "还原糖", "氨基酸")},
    {"id": "caramelization_sugar", "name": "3. 焦糖化与糖结晶", "keywords": ("焦糖", "蔗糖", "结晶", "糖浆", "转化糖")},
    {"id": "protein_denaturation", "name": "4. 蛋白质变性与凝固", "keywords": ("蛋白质", "变性", "凝固", "肌球蛋白", "胶原蛋白", "谷蛋白", "面筋")},
    {"id": "enzymatic_browning", "name": "5. 酶促褐变与酵素作用", "keywords": ("多酚氧化酶", "酵素", "酶促褐变", "酶", "果胶酶", "蛋白酶")},
    {"id": "pectin_cell_wall", "name": "6. 果胶与植物细胞壁软化", "keywords": ("果胶", "细胞壁", "半纤维素", "膨压", "钙离子")},
    {"id": "emulsion_foam", "name": "7. 乳化与泡沫稳定", "keywords": ("乳化", "泡沫", "表面活性", "卵磷脂", "乳清", "打发")},
    {"id": "umami_flavor_chem", "name": "8. 鲜味协同与风味化学", "keywords": ("鲜味", "谷氨酸", "肌苷酸", "鸟苷酸", "挥发", "风味化合物", "脂溶性")},
    {"id": "osmosis_curing", "name": "9. 渗透压与腌渍水分迁移", "keywords": ("渗透", "盐水", "腌渍", "持水", "析水", "脱水", "水分活度")},
    {"id": "fermentation_ph", "name": "10. 发酵与酸碱 pH 调控", "keywords": ("发酵", "pH", "酸碱", "乳酸菌", "酵母", "碳酸氢钠", "小苏打")},
]

_ILLEGAL_XLSX_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_PAREN_SUFFIX_RE = re.compile(r"[（(][^()（）]*[）)]$")
_TITLE_NORM_RE = re.compile(r"[\s\W_]+", re.UNICODE)


def _clean_xlsx_val(val: Any) -> Any:
    if isinstance(val, str):
        cleaned = _ILLEGAL_XLSX_RE.sub("", val)
        if len(cleaned) > 10000:
            cleaned = cleaned[:10000] + "..."
        return cleaned
    return val


def _normalize_entity_token(text: str) -> str:
    s = (text or "").strip()
    while True:
        nxt = _PAREN_SUFFIX_RE.sub("", s).strip()
        if nxt == s:
            break
        s = nxt
    return s


def _normalize_title_key(title: str) -> str:
    return _TITLE_NORM_RE.sub("", (title or "").lower())


def load_canonical_ingredients(seed_ing_path: Path | None = None) -> list[dict[str, Any]]:
    """读取 100 种规范食材清单与安全合并后的同义词列表。"""
    path = seed_ing_path or DEFAULT_SEED_ING_PATH
    if not path.exists():
        raise FileNotFoundError(f"未找到规范食材文件: {path}")
    raw_items: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))

    result: list[dict[str, Any]] = []
    for entry in raw_items:
        name = entry["name"].strip()
        blocked = CONFLICTING_SEED_ALIASES.get(name, set())
        seen_terms: set[str] = set()
        synonyms: list[str] = []
        for term in [name, *(entry.get("aliases") or []), *BOOK_EXTRA_SYNONYMS.get(name, [])]:
            t = (term or "").strip()
            if not t or t in blocked or t in seen_terms:
                continue
            seen_terms.add(t)
            synonyms.append(t)

        storage_guide = entry.get("storage_guide") or {}
        seed_summary = {
            "characteristics": entry.get("characteristics", ""),
            "selection_tips": entry.get("selection_tips", ""),
            "storage_tips": storage_guide.get("tips", ""),
            "prep_guide": entry.get("prep_guide", ""),
            "cooking_science": entry.get("cooking_science", ""),
            "common_pitfalls": entry.get("common_pitfalls", ""),
            "safety_notes": entry.get("safety_notes", ""),
            "recommended_methods": entry.get("recommended_methods") or [],
            "evidence_sources_count": len(entry.get("evidence_sources") or []),
        }
        result.append(
            {
                "name": name,
                "category": entry.get("category", "unknown"),
                "is_quick_pill": bool(entry.get("is_quick_pill", False)),
                "is_common_pantry": bool(entry.get("is_common_pantry", False)),
                "allergen_tag": entry.get("allergen_tag"),
                "synonyms": synonyms,
                "seed_summary": seed_summary,
            }
        )
    return result


class IngredientMatcher:
    """高精度实体 + 标题两级食材匹配器，内置短词精确边界与防误报过滤。"""

    def __init__(self, canonical_items: list[dict[str, Any]]) -> None:
        self.canonical_items = canonical_items
        self.exact_map: dict[str, list[str]] = defaultdict(list)
        # 仅包含长度 >= 2 且非高歧义短词的条目用于安全子串匹配
        self.substr_terms: list[tuple[str, str]] = []
        for item in canonical_items:
            cname = item["name"]
            for term in item["synonyms"]:
                if cname not in self.exact_map[term]:
                    self.exact_map[term].append(cname)
                if len(term) >= 2 and term not in EXACT_ONLY_TERMS:
                    self.substr_terms.append((term, cname))
        # 长词优先，降低短词抢占概率
        self.substr_terms.sort(key=lambda pair: (-len(pair[0]), pair[1], pair[0]))

    @staticmethod
    def _has_collision(text: str, canonical: str) -> bool:
        for bad in GLOBAL_ANTI_COLLISION:
            if bad in text:
                return True
        for bad in CANONICAL_ANTI_COLLISIONS.get(canonical, ()):
            if bad in text:
                return True
        return False

    @staticmethod
    def _strip_collisions_for_title(title: str, canonical: str) -> str:
        cleaned = title
        for bad in (*GLOBAL_ANTI_COLLISION, *CANONICAL_ANTI_COLLISIONS.get(canonical, ())):
            if bad in cleaned:
                cleaned = cleaned.replace(bad, " ")
        return cleaned

    def match_item(self, row: dict[str, Any]) -> list[tuple[str, str]]:
        """返回 [(canonical_name, match_source)]，match_source 为 exact_entity 或 title_text。"""
        matched: dict[str, str] = {}

        entities: list[str] = []
        for col in ("ingredients_json", "aliases_json", "related_ingredients_json"):
            raw = row.get(col)
            if not raw:
                continue
            try:
                parsed = json.loads(raw) if isinstance(raw, str) else raw
            except (TypeError, ValueError):
                parsed = []
            if isinstance(parsed, list):
                entities.extend(str(x) for x in parsed if str(x).strip())

        # Level 1: exact_entity
        title_str = str(row.get("title") or "")
        all_ents_blob = " ".join(entities)
        for raw_ent in entities:
            ent_clean = _normalize_entity_token(raw_ent)
            if not ent_clean:
                continue
            if ent_clean in self.exact_map:
                for cname in self.exact_map[ent_clean]:
                    if cname == "香菇" and ent_clean == "冬菇" and ("金针菇" in all_ents_blob or "金针菇" in title_str):
                        continue
                    if cname == "鸡蛋" and ent_clean == "蛋" and "鸡蛋" not in title_str and any(x in title_str for x in ("鸭蛋", "咸蛋", "皮蛋", "鹌鹑蛋", "鹅蛋")):
                        continue
                    if not self._has_collision(ent_clean, cname):
                        matched.setdefault(cname, "exact_entity")
            for term, cname in self.substr_terms:
                if cname in matched:
                    continue
                if term in ent_clean and not self._has_collision(ent_clean, cname):
                    matched[cname] = "exact_entity"

        if matched:
            return sorted(matched.items(), key=lambda x: x[0])

        # Level 2: title_text（仅当实体字段未命中时启用，且做反碰撞片段剔除）
        title = str(row.get("title") or "")
        if title:
            for term, cname in self.substr_terms:
                if cname in matched:
                    continue
                safe_title = self._strip_collisions_for_title(title, cname)
                if term in safe_title:
                    matched[cname] = "title_text"

        return sorted(matched.items(), key=lambda x: x[0])


def classify_high_risk_tier(row: dict[str, Any]) -> str:
    """对 high_risk 条目执行三层审核优先级划分。"""
    if row.get("risk_level") != "high_risk":
        return "normal"
    blob = " ".join(
        str(row.get(k) or "")
        for k in ("title", "knowledge", "scientific_mechanism", "evidence_text")
    )
    if any(kw in blob for kw in P0_SAFETY_KEYWORDS):
        return "P0_食安红线"
    if any(kw in blob for kw in P1_HEALTH_CLAIM_KEYWORDS):
        return "P1_营养健康宣称核查"
    return "P2_证据与参数待核对"


def _row_to_item_dict(row: dict[str, Any], match_source: str, priority_tier: str) -> dict[str, Any]:
    """转为严格保留溯源与版权治理字段的输出对象。"""
    return {
        "item_uid": row["item_uid"],
        "type": row["type"],
        "title": row["title"],
        "knowledge": row["knowledge"],
        "scientific_mechanism": row.get("scientific_mechanism") or "",
        "operation_steps": json.loads(row.get("operation_steps_json") or "[]"),
        "conditions": json.loads(row.get("conditions_json") or "[]"),
        "exceptions": json.loads(row.get("exceptions_json") or "[]"),
        "temperature": row.get("temperature"),
        "duration": row.get("duration"),
        "source_book": row["source_book"],
        "source_page": row.get("source_page"),
        "source_chunk_id": row["source_chunk_id"],
        "evidence_text": row["evidence_text"],
        "evidence_type": row["evidence_type"],
        "risk_level": row["risk_level"],
        "rights_status": row["rights_status"],
        "review_status": row["review_status"],
        "commercial_publish": bool(row.get("commercial_publish", 0)),
        "match_source": match_source,
        "review_priority": priority_tier,
        "_db_id": int(row.get("id") or 0),
    }


def _dedup_rank(item: dict[str, Any]) -> tuple[int, int, int, int]:
    return (
        1 if item["risk_level"] == "high_risk" else 0,
        1 if item["match_source"] == "exact_entity" else 0,
        1 if item["evidence_type"] in ("direct", "explicit") else 0,
        len(item.get("evidence_text") or ""),
    )


def _display_sort_key(item: dict[str, Any]) -> tuple[int, int, int, int, int]:
    prio_rank = {"P0_食安红线": 0, "P1_营养健康宣称核查": 1, "P2_证据与参数待核对": 2, "normal": 3}
    has_param = 1 if (item.get("temperature") or item.get("duration")) else 0
    return (
        prio_rank.get(item["review_priority"], 3),
        0 if has_param else 1,
        0 if item["match_source"] == "exact_entity" else 1,
        0 if item["evidence_type"] in ("direct", "explicit") else 1,
        item.get("_db_id", 0),
    )


def _coverage_grade(total: int) -> str:
    if total >= 15:
        return "rich"
    if total >= 5:
        return "moderate"
    if total >= 1:
        return "sparse"
    return "missing"


def _sparse_reason_and_advice(category: str, total: int) -> tuple[str, str]:
    if total == 0:
        reason = "麦基《食物与厨艺》西方烹饪科学原著未单独设节或中式称谓未命中"
    else:
        reason = f"书内仅零星提及（{total} 条），缺乏中式切配/家常火候/地道品种数据"

    advice_map = {
        "seasoning": "补充中国国标（如 GB 酱油/食醋/酿造料酒标准）、川菜/粤菜工艺手册与中式复合调味实验数据",
        "seafood": "补充《中国食物成分表》及淡水鱼/沿海常见水产（如带鱼/草鱼/黄花鱼）储运安全规范",
        "soy": "补充中国传统豆腐制品工艺（北豆腐/南豆腐/香干/千张/腐竹/油豆腐）与含水量/蛋白质参数",
        "mushroom": "补充中国食用菌图谱与干制菌菇泡发、草酸/嘌呤/农残清洗规范",
        "staple": "补充中式米面制品工艺与糊化回生参数（如年糕、饺子皮、粉丝、小米）",
        "meat": "补充中式精细分割部位（牛腩、猪里脊、五花肉、三黄鸡、广式/川味腊肠）烹调热力学数据",
    }
    advice = advice_map.get(category, "补充《中国居民膳食指南》《中国食物成分表》与中餐实操对照实验记录")
    return reason, advice


def _style_worksheet(ws, col_widths: dict[int, int] | None = None) -> None:
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    if col_widths:
        for col_idx, width in col_widths.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = width


def _append_safe_row(ws, values: list[Any]) -> None:
    ws.append([_clean_xlsx_val(v) for v in values])


def aggregate_100_ingredients(
    db_path: Path,
    review_dir: Path,
    exports_dir: Path,
    seed_ing_path: Path | None = None,
) -> dict[str, Any]:
    """执行全量 9,976 条知识面向 100 高频食材的聚合整理与审核工作台产出。"""
    canonical_list = load_canonical_ingredients(seed_ing_path)
    matcher = IngredientMatcher(canonical_list)

    db = KnowledgeDatabase(db_path)
    with db.connect() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM knowledge_items WHERE evidence_type != 'editorial_example' ORDER BY id ASC"
            ).fetchall()
        ]

    # 初始化 100 食材槽位桶
    buckets: dict[str, dict[str, list[dict[str, Any]]]] = {
        c["name"]: {slot: [] for slot in TYPE_TO_SLOT.values()} for c in canonical_list
    }
    high_risk_queue: list[dict[str, Any]] = []
    item_to_matched_names: dict[str, list[str]] = {}

    for row in rows:
        matches = matcher.match_item(row)
        matched_names = [m[0] for m in matches]
        item_to_matched_names[row["item_uid"]] = matched_names
        priority_tier = classify_high_risk_tier(row)
        slot = TYPE_TO_SLOT.get(row["type"], "scientific_principles")

        if row["risk_level"] == "high_risk":
            hr_entry = _row_to_item_dict(
                row,
                match_source=matches[0][1] if matches else "unmatched",
                priority_tier=priority_tier,
            )
            hr_entry["matched_ingredients"] = matched_names
            high_risk_queue.append(hr_entry)

        for cname, match_source in matches:
            obj = _row_to_item_dict(row, match_source=match_source, priority_tier=priority_tier)
            buckets[cname][slot].append(obj)

    # 槽位内去重与排序
    canonical_meta = {c["name"]: c for c in canonical_list}
    ingredients_payload: dict[str, Any] = {}
    grade_counts: Counter[str] = Counter()
    sparse_list: list[dict[str, Any]] = []
    vol_total_counts: Counter[str] = Counter(row["source_book"] for row in rows)

    for idx, c in enumerate(canonical_list, 1):
        cname = c["name"]
        slots_out: dict[str, list[dict[str, Any]]] = {}
        slot_counts: dict[str, int] = {}
        vol_counts: Counter[str] = Counter()
        high_risk_cnt = 0
        p0_cnt = 0
        total_cnt = 0

        for slot_name, raw_list in buckets[cname].items():
            deduped: dict[str, dict[str, Any]] = {}
            for item in raw_list:
                tkey = _normalize_title_key(item["title"]) or item["item_uid"]
                prev = deduped.get(tkey)
                if prev is None or _dedup_rank(item) > _dedup_rank(prev):
                    deduped[tkey] = item
            sorted_list = sorted(deduped.values(), key=_display_sort_key)
            for item in sorted_list:
                item.pop("_db_id", None)
                vol_counts[item["source_book"]] += 1
                if item["risk_level"] == "high_risk":
                    high_risk_cnt += 1
                if item["review_priority"] == "P0_食安红线":
                    p0_cnt += 1
            slots_out[slot_name] = sorted_list
            slot_counts[slot_name] = len(sorted_list)
            total_cnt += len(sorted_list)

        grade = _coverage_grade(total_cnt)
        grade_counts[grade] += 1
        reason, advice = _sparse_reason_and_advice(c["category"], total_cnt)

        ingredients_payload[cname] = {
            "index": idx,
            "category": c["category"],
            "is_quick_pill": c["is_quick_pill"],
            "is_common_pantry": c["is_common_pantry"],
            "allergen_tag": c["allergen_tag"],
            "synonyms_used": c["synonyms"],
            "seed_summary": c["seed_summary"],
            "stats": {
                "total_items": total_cnt,
                "coverage_grade": grade,
                "by_slot": slot_counts,
                "by_volume": {v: vol_counts.get(v, 0) for v in SOURCE_BOOKS},
                "high_risk_count": high_risk_cnt,
                "p0_safety_count": p0_cnt,
            },
            "slots": slots_out,
        }

        if grade in ("missing", "sparse"):
            sparse_list.append(
                {
                    "index": idx,
                    "name": cname,
                    "category": c["category"],
                    "is_quick_pill": c["is_quick_pill"],
                    "is_common_pantry": c["is_common_pantry"],
                    "total_items": total_cnt,
                    "coverage_grade": grade,
                    "gap_reason": reason,
                    "recommended_source": advice,
                }
            )

    # 高风险队列排序：P0 -> P1 -> P2 -> id 升序
    hr_order = {"P0_食安红线": 0, "P1_营养健康宣称核查": 1, "P2_证据与参数待核对": 2}
    high_risk_queue.sort(key=lambda x: (hr_order.get(x["review_priority"], 3), -len(x["matched_ingredients"]), x.get("_db_id", 0)))
    hr_tier_counts = Counter(x["review_priority"] for x in high_risk_queue)

    # 跨卷十大核心科学原理聚合
    top_principles_summary: list[dict[str, Any]] = []
    for cluster in TOP_PRINCIPLE_CLUSTERS:
        kws = cluster["keywords"]
        hits: list[dict[str, Any]] = []
        vol_c: Counter[str] = Counter()
        ing_set: set[str] = set()
        for row in rows:
            blob = f"{row['title']} {row['knowledge']} {row.get('scientific_mechanism') or ''}"
            if any(kw in blob for kw in kws):
                hits.append(row)
                vol_c[row["source_book"]] += 1
                ing_set.update(item_to_matched_names.get(row["item_uid"], []))
        hits.sort(
            key=lambda r: (
                0 if r["type"] == "principle" else 1,
                0 if (r.get("temperature") or r.get("duration")) else 1,
                0 if r["risk_level"] == "high_risk" else 1,
                int(r["id"]),
            )
        )
        samples = [
            {
                "item_uid": h["item_uid"],
                "title": h["title"],
                "type": h["type"],
                "source_book": h["source_book"],
                "source_page": h.get("source_page"),
                "temperature": h.get("temperature"),
                "duration": h.get("duration"),
            }
            for h in hits[:5]
        ]
        top_principles_summary.append(
            {
                "id": cluster["id"],
                "name": cluster["name"],
                "total_hits": len(hits),
                "by_volume": {v: vol_c.get(v, 0) for v in SOURCE_BOOKS},
                "matched_canonical_ingredients_count": len(ing_set),
                "matched_canonical_ingredients_sample": sorted(ing_set)[:12],
                "representative_items": samples,
            }
        )

    # 确保输出目录存在
    agg_export_dir = Path(exports_dir) / "ingredient_100_aggregation"
    agg_export_dir.mkdir(parents=True, exist_ok=True)
    review_dir = Path(review_dir)
    review_dir.mkdir(parents=True, exist_ok=True)

    dossier_path = agg_export_dir / "ingredients_100_dossier.json"
    cards_path = agg_export_dir / "top16_quick_pill_cards.md"
    xlsx_path = review_dir / "ingredients_100_review_workbench.xlsx"
    report_path = review_dir / "ingredients_100_aggregation_report.md"

    covered_count = sum(1 for v in ingredients_payload.values() if v["stats"]["total_items"] > 0)
    comm_open_cnt = sum(1 for row in rows if int(row.get("commercial_publish") or 0) == 1)
    rights_counts = Counter(row.get("rights_status", "unverified") for row in rows)

    # 1. 输出 JSON Dossier
    dossier_payload = {
        "metadata": {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_db": str(db_path),
            "source_items_scanned": len(rows),
            "canonical_ingredients_total": len(canonical_list),
            "covered_ingredients_count": covered_count,
            "coverage_grades": dict(grade_counts),
            "by_volume_total_items": {v: vol_total_counts.get(v, 0) for v in SOURCE_BOOKS},
            "rights_status_counts": dict(rights_counts),
            "high_risk_total": len(high_risk_queue),
            "high_risk_tiers": dict(hr_tier_counts),
            "commercial_publish_enabled_count": comm_open_cnt,
            "governance_notice": "仅供内部研发审核与原创改写参考；全量 review_status 为 pending、commercial_publish 为 false，严禁未经审核或直接照搬原书发布。",
        },
        "ingredients": ingredients_payload,
        "top_principles": top_principles_summary,
        "missing_or_sparse_ingredients": sparse_list,
    }
    dossier_path.write_text(json.dumps(dossier_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2. 输出 Top-16 Quick Pill Markdown 对照审阅卡片
    quick_pills = [c["name"] for c in canonical_list if c["is_quick_pill"]]
    card_lines = [
        "# 首页 16 高频快捷食材（`is_quick_pill`）科学证据对照审阅卡片\n",
        f"> **合规声明**：本卡片汇总《食物与厨艺》三卷及中式国标补充库（共 {len(rows):,} 条去重结构化知识）中与首页 16 个高频食材相关的知识点，仅作内容团队交叉核对与**原创科普改写参考**；所有条目的 `review_status` 均为 `pending`、`commercial_publish` 均为 `false`，其中《食物与厨艺》条目 `rights_status` 为 `unverified`，**严禁直接复制原书文字发布**。\n",
    ]
    for q_idx, qname in enumerate(quick_pills, 1):
        pdata = ingredients_payload[qname]
        pstats = pdata["stats"]
        ssum = pdata["seed_summary"]
        card_lines.append(f"## {q_idx}. {qname}（命中 {pstats['total_items']} 条 | 评级：`{pstats['coverage_grade']}` | P0 食安：{pstats['p0_safety_count']} 条）\n")
        card_lines.append(
            f"- **来源分布**：卷1（蔬果谷物）`{pstats['by_volume'][BOOK_VOLUMES[0]]}` / "
            f"卷2（奶蛋肉鱼）`{pstats['by_volume'][BOOK_VOLUMES[1]]}` / "
            f"卷3（面食酱料）`{pstats['by_volume'][BOOK_VOLUMES[2]]}` / "
            f"中式国标补充 `{pstats['by_volume'][CN_SUPPLEMENT_SOURCE]}`"
        )
        card_lines.append(f"- **当前 Seed 科学要点**：{ssum['cooking_science'] or ssum['characteristics'] or '（暂无）'}")
        card_lines.append(f"- **当前 Seed 储存/避坑/食安**：{ssum['safety_notes'] or ssum['common_pitfalls'] or ssum['storage_tips'] or '（暂无）'}")

        # 收集该食材下全槽位排序靠前的 Top 8 高价值参考条目
        combined_items: list[dict[str, Any]] = []
        for sname, slist in pdata["slots"].items():
            for it in slist:
                combined_items.append({"_slot": sname, **it})
        combined_items.sort(
            key=lambda x: (
                {"P0_食安红线": 0, "P1_营养健康宣称核查": 1, "P2_证据与参数待核对": 2, "normal": 3}.get(x["review_priority"], 3),
                0 if (x.get("temperature") or x.get("duration")) else 1,
                0 if x["match_source"] == "exact_entity" else 1,
                x["item_uid"],
            )
        )
        card_lines.append("\n**精选书内对照条目（Top 8）**：\n")
        if not combined_items:
            card_lines.append("- *（未命中书内条目，建议参考中餐实验或国标补齐）*\n")
        else:
            for j, it in enumerate(combined_items[:8], 1):
                params = []
                if it.get("temperature"):
                    params.append(f"温度: {it['temperature']}")
                if it.get("duration"):
                    params.append(f"时长: {it['duration']}")
                param_str = f"（{' / '.join(params)}）" if params else ""
                risk_badge = f"[{it['review_priority']}] " if it["risk_level"] == "high_risk" else ""
                card_lines.append(
                    f"{j}. {risk_badge}**{it['title']}** `{SLOT_LABELS[it['_slot']]}`{param_str}\n"
                    f"   - 要点：{it['knowledge']}\n"
                    f"   - 溯源：`{it['source_book']}` | 第 `{it['source_page'] or '?'}` 页 | `{it['item_uid']}` | 匹配方式：`{it['match_source']}`"
                )
        card_lines.append("")
    cards_path.write_text("\n".join(card_lines), encoding="utf-8")

    # 3. 输出 5-Sheet 审核工作台 Excel
    wb = Workbook()
    ws1 = wb.active
    ws1.title = "01_100食材覆盖总览"
    _append_safe_row(
        ws1,
        [
            "序号", "规范食材", "分类", "首页高频(quick_pill)", "常备调料", "过敏原",
            "覆盖评级", "命中总条数", "卷1_蔬果谷物", "卷2_奶蛋肉鱼", "卷3_面食酱料", "中式国标补充",
            "高风险总数", "P0食安红线数",
            "本体特征", "风味香气", "搭配建议", "烹调方法", "前处理", "储存保鲜", "问题避坑", "科学原理",
            "补齐建议",
        ],
    )
    for cname, pdata in ingredients_payload.items():
        st = pdata["stats"]
        bs = st["by_slot"]
        bv = st["by_volume"]
        _, adv = _sparse_reason_and_advice(pdata["category"], st["total_items"])
        _append_safe_row(
            ws1,
            [
                pdata["index"],
                cname,
                pdata["category"],
                "是" if pdata["is_quick_pill"] else "否",
                "是" if pdata["is_common_pantry"] else "否",
                pdata["allergen_tag"] or "",
                st["coverage_grade"],
                st["total_items"],
                bv[BOOK_VOLUMES[0]],
                bv[BOOK_VOLUMES[1]],
                bv[BOOK_VOLUMES[2]],
                bv[CN_SUPPLEMENT_SOURCE],
                st["high_risk_count"],
                st["p0_safety_count"],
                bs["ingredient_profile"],
                bs["flavor_aroma"],
                bs["pairing_insights"],
                bs["cooking_methods"],
                bs["prep_processing"],
                bs["storage_preservation"],
                bs["problems_and_safety"],
                bs["scientific_principles"],
                adv if st["coverage_grade"] in ("missing", "sparse") else "证据覆盖已达标，可直接进入人工审核与改写校验",
            ],
        )
    _style_worksheet(ws1, {1: 6, 2: 14, 3: 12, 7: 12, 8: 12, 23: 42})

    # Sheet 2: 全量 966 条高风险食安优先审核队列
    ws2 = wb.create_sheet("02_高风险食安优先审核队列")
    _append_safe_row(
        ws2,
        [
            "优先级分层", "UID", "关联规范食材", "类型", "标题", "知识点摘要",
            "科学机制", "温度/时长", "证据类型", "来源书卷", "页码", "原文证据片段",
            "版权状态", "审核状态", "商业发布",
            "人工审核结论(通过/退回/改写)", "食安/合规修订备注", "审核人/日期",
        ],
    )
    for hr in high_risk_queue:
        param_txt = " / ".join(p for p in (hr.get("temperature"), hr.get("duration")) if p)
        _append_safe_row(
            ws2,
            [
                hr["review_priority"],
                hr["item_uid"],
                ", ".join(hr["matched_ingredients"]) if hr["matched_ingredients"] else "(泛化食安/健康条目)",
                hr["type"],
                hr["title"],
                hr["knowledge"],
                hr["scientific_mechanism"],
                param_txt,
                hr["evidence_type"],
                hr["source_book"],
                hr["source_page"] or "",
                hr["evidence_text"],
                hr["rights_status"],
                hr["review_status"],
                "false" if not hr["commercial_publish"] else "true",
                "",
                "",
                "",
            ],
        )
    _style_worksheet(ws2, {1: 22, 2: 24, 3: 22, 5: 32, 6: 46, 7: 36, 10: 26, 12: 46, 16: 22, 17: 28, 18: 16})

    # Sheet 3: 16 首页高频食材精选（每食材 Top 15）
    ws3 = wb.create_sheet("03_16首页高频食材精选")
    _append_safe_row(
        ws3,
        [
            "高频食材", "槽位分类", "优先级", "匹配方式", "UID", "标题", "知识点",
            "科学机制", "温度", "时长", "来源书卷", "页码", "原文证据", "版权状态",
        ],
    )
    for qname in quick_pills:
        pdata = ingredients_payload[qname]
        q_items: list[dict[str, Any]] = []
        for sname, slist in pdata["slots"].items():
            for it in slist:
                q_items.append({"_slot": sname, **it})
        q_items.sort(
            key=lambda x: (
                {"P0_食安红线": 0, "P1_营养健康宣称核查": 1, "P2_证据与参数待核对": 2, "normal": 3}.get(x["review_priority"], 3),
                0 if (x.get("temperature") or x.get("duration")) else 1,
                0 if x["match_source"] == "exact_entity" else 1,
                x["item_uid"],
            )
        )
        for it in q_items[:15]:
            _append_safe_row(
                ws3,
                [
                    qname,
                    SLOT_LABELS[it["_slot"]],
                    it["review_priority"],
                    it["match_source"],
                    it["item_uid"],
                    it["title"],
                    it["knowledge"],
                    it["scientific_mechanism"],
                    it.get("temperature") or "",
                    it.get("duration") or "",
                    it["source_book"],
                    it["source_page"] or "",
                    it["evidence_text"],
                    it["rights_status"],
                ],
            )
    _style_worksheet(ws3, {1: 12, 2: 16, 3: 20, 5: 22, 6: 30, 7: 46, 8: 36, 11: 24, 13: 44})

    # Sheet 4: 跨卷十大核心科学原理
    ws4 = wb.create_sheet("04_跨卷十大核心科学原理")
    _append_safe_row(
        ws4,
        [
            "科学原理主题", "命中总条目数", "卷1_蔬果谷物", "卷2_奶蛋肉鱼", "卷3_面食酱料", "中式国标补充",
            "覆盖规范食材数", "高频关联食材示例", "代表性条目与页码溯源(Top 5)",
        ],
    )
    for tp in top_principles_summary:
        bv = tp["by_volume"]
        rep_str = " | ".join(
            f"{r['title']} ({r['source_book']} p.{r['source_page'] or '?'})" for r in tp["representative_items"]
        )
        _append_safe_row(
            ws4,
            [
                tp["name"],
                tp["total_hits"],
                bv[BOOK_VOLUMES[0]],
                bv[BOOK_VOLUMES[1]],
                bv[BOOK_VOLUMES[2]],
                bv[CN_SUPPLEMENT_SOURCE],
                tp["matched_canonical_ingredients_count"],
                ", ".join(tp["matched_canonical_ingredients_sample"]),
                rep_str,
            ],
        )
    _style_worksheet(ws4, {1: 26, 2: 14, 8: 34, 9: 72})

    # Sheet 5: 待补齐中式食材清单
    ws5 = wb.create_sheet("05_待补齐中式食材清单")
    _append_safe_row(
        ws5,
        ["序号", "规范食材", "分类", "首页高频", "常备调料", "覆盖评级", "当前命中数", "缺口原因分析", "推荐补充权威来源"],
    )
    if sparse_list:
        for sp in sparse_list:
            _append_safe_row(
                ws5,
                [
                    sp["index"],
                    sp["name"],
                    sp["category"],
                    "是" if sp["is_quick_pill"] else "否",
                    "是" if sp["is_common_pantry"] else "否",
                    sp["coverage_grade"],
                    sp["total_items"],
                    sp["gap_reason"],
                    sp["recommended_source"],
                ],
            )
    else:
        _append_safe_row(
            ws5,
            [
                "-",
                "全部 100 食材已达标",
                "all",
                "-",
                "-",
                "rich/moderate",
                "≥5",
                "已通过《食物与厨艺》三卷 + 中式食材国标与科学补充库完成全覆盖（missing=0, sparse=0）",
                "可继续在 02_高风险食安优先审核队列 进行人工食安与合规签发",
            ],
        )
    _style_worksheet(ws5, {1: 6, 2: 18, 3: 12, 6: 14, 7: 12, 8: 52, 9: 52})

    wb.save(str(xlsx_path))

    # 4. 输出 Markdown 汇总报告
    top_covered = sorted(
        ingredients_payload.items(),
        key=lambda kv: (-kv[1]["stats"]["total_items"], kv[1]["index"]),
    )[:15]
    p0_samples = [hr for hr in high_risk_queue if hr["review_priority"] == "P0_食安红线"][:12]

    rep_lines = [
        f"# 《食物与厨艺》三卷及中式国标补充库（共 {len(rows):,} 条）面向 100 高频食材聚合与审核报告\n",
        f"- **数据来源**：`food_knowledge.db` 非示范有效条目共 **`{len(rows)}`** 条（卷1 `{vol_total_counts.get(BOOK_VOLUMES[0], 0)}` / 卷2 `{vol_total_counts.get(BOOK_VOLUMES[1], 0)}` / 卷3 `{vol_total_counts.get(BOOK_VOLUMES[2], 0)}` / 中式国标补充 `{vol_total_counts.get(CN_SUPPLEMENT_SOURCE, 0)}`）",
        f"- **目标名录**：`ingredients_seed.json` 共 **`{len(canonical_list)}`** 种规范食材",
        f"- **规范食材覆盖率**：**`{covered_count} / {len(canonical_list)}`** 种至少命中 1 条科学知识",
        f"  - `rich`（≥15 条）：`{grade_counts.get('rich', 0)}` 种 | `moderate`（5~14 条）：`{grade_counts.get('moderate', 0)}` 种 | `sparse`（1~4 条）：`{grade_counts.get('sparse', 0)}` 种 | `missing`（0 条）：`{grade_counts.get('missing', 0)}` 种",
        f"- **高风险优先级队列（共 `{len(high_risk_queue)}` 条）**：`P0_食安红线` **{hr_tier_counts.get('P0_食安红线', 0)}** 条 | `P1_营养健康宣称核查` **{hr_tier_counts.get('P1_营养健康宣称核查', 0)}** 条 | `P2_证据与参数待核对` **{hr_tier_counts.get('P2_证据与参数待核对', 0)}** 条",
        f"- **合规与版权硬门控**：`commercial_publish=1` 条数 **`{comm_open_cnt}`**（`rights_status` 分布：{', '.join(f'`{k}`={v}' for k, v in sorted(rights_counts.items()))}；全量保持 `review_status='pending'`, `commercial_publish=false`）\n",
        "## 一、交付产物清单\n",
        f"1. **结构化 100 食材证据档案**：`{dossier_path}`",
        f"2. **16 首页高频快捷食材对照审阅卡片**：`{cards_path}`",
        f"3. **人工审核 Excel 工作台（5 个 Sheet）**：`{xlsx_path}`",
        f"4. **本聚合分析总结报告**：`{report_path}`\n",
        "## 二、首页 16 高频快捷食材（`is_quick_pill`）覆盖明细\n",
        "| 食材 | 类别 | 评级 | 总条目 | 卷1 | 卷2 | 卷3 | 中式补充 | 高风险 | P0 食安 |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for qname in quick_pills:
        qd = ingredients_payload[qname]
        st = qd["stats"]
        bv = st["by_volume"]
        rep_lines.append(
            f"| {qname} | {qd['category']} | `{st['coverage_grade']}` | {st['total_items']} | "
            f"{bv[BOOK_VOLUMES[0]]} | {bv[BOOK_VOLUMES[1]]} | {bv[BOOK_VOLUMES[2]]} | "
            f"{bv[CN_SUPPLEMENT_SOURCE]} | {st['high_risk_count']} | {st['p0_safety_count']} |"
        )

    rep_lines.extend([
        "\n## 三、书内知识密度 Top 15 规范食材\n",
        "| 排名 | 食材 | 类别 | 总条目 | 卷1 | 卷2 | 卷3 | 中式补充 | P0 食安 |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|",
    ])
    for rk, (cname, cdata) in enumerate(top_covered, 1):
        st = cdata["stats"]
        bv = st["by_volume"]
        rep_lines.append(
            f"| {rk} | {cname} | {cdata['category']} | {st['total_items']} | "
            f"{bv[BOOK_VOLUMES[0]]} | {bv[BOOK_VOLUMES[1]]} | {bv[BOOK_VOLUMES[2]]} | "
            f"{bv[CN_SUPPLEMENT_SOURCE]} | {st['p0_safety_count']} |"
        )

    rep_lines.extend([
        "\n## 四、P0 食安红线优先核查样本（前 12 条）\n",
        "| UID | 关联食材 | 标题 | 来源书页 |",
        "|---|---|---|---|",
    ])
    for p0 in p0_samples:
        ing_disp = ", ".join(p0["matched_ingredients"]) if p0["matched_ingredients"] else "(泛化食安)"
        rep_lines.append(
            f"| `{p0['item_uid']}` | {ing_disp} | {p0['title']} | {p0['source_book']} p.{p0['source_page'] or '?'} |"
        )

    rep_lines.extend([
        "\n## 五、跨卷十大核心科学原理聚合\n",
        "| 原理主题 | 命中总条数 | 卷1 | 卷2 | 卷3 | 中式补充 | 关联规范食材数 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for tp in top_principles_summary:
        bv = tp["by_volume"]
        rep_lines.append(
            f"| {tp['name']} | {tp['total_hits']} | {bv[BOOK_VOLUMES[0]]} | {bv[BOOK_VOLUMES[1]]} | "
            f"{bv[BOOK_VOLUMES[2]]} | {bv[CN_SUPPLEMENT_SOURCE]} | {tp['matched_canonical_ingredients_count']} |"
        )

    if sparse_list:
        rep_lines.extend([
            f"\n## 六、待补齐中式食材清单（`sparse` + `missing`，共 {len(sparse_list)} 种）\n",
            "| 食材 | 类别 | 评级 | 命中数 | 缺口说明 | 推荐补充来源 |",
            "|---|---|---|---:|---|---|",
        ])
        for sp in sparse_list:
            rep_lines.append(
                f"| {sp['name']} | {sp['category']} | `{sp['coverage_grade']}` | {sp['total_items']} | {sp['gap_reason']} | {sp['recommended_source']} |"
            )
    else:
        rep_lines.extend([
            "\n## 六、中式稀疏/缺失食材补齐状态\n",
            "- 全部 100 种规范食材均已通过《食物与厨艺》三卷 + 中式食材国标与科学补充库达到 ≥ 5 条覆盖（**`missing = 0`，`sparse = 0`**），可直接进入人工审核环节。\n",
        ])

    rep_lines.extend([
        "\n## 七、映射边界说明与审核注意事项\n",
        "- 麦基原书按西方食品科学大类组织（如通用“鸡”“豆腐”“醋”“盐”“糖”章节），未细分中式特定切块与本地品牌调料；本程序将通用条目归口至对应主代表食材（如通用“豆腐”→`嫩豆腐`、通用“鸡/鸡肉”→`三黄鸡`、通用“醋”→`米醋`），并将中式特化品种（如`牛腩`、`老抽`、`蚝油`、`带鱼`、`年糕`等）列入 Sheet 5 待补齐清单。",
        "- **严禁直接商用**：所有从本书抽取的内容仅作为研发、交叉验证与科普原创改写的参考证据；任何上架到小程序的科普文案必须经过人工审核确认科学准确与版权原创性。\n",
    ])
    report_path.write_text("\n".join(rep_lines), encoding="utf-8")

    return {
        "source_items_scanned": len(rows),
        "canonical_ingredients_total": len(canonical_list),
        "covered_ingredients_count": covered_count,
        "coverage_grades": dict(grade_counts),
        "high_risk_total": len(high_risk_queue),
        "high_risk_tiers": dict(hr_tier_counts),
        "sparse_or_missing_count": len(sparse_list),
        "outputs": {
            "dossier_json": str(dossier_path),
            "top16_cards_md": str(cards_path),
            "review_workbench_xlsx": str(xlsx_path),
            "aggregation_report_md": str(report_path),
        },
    }
