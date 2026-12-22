const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  ImageRun, Header, Footer, AlignmentType, HeadingLevel,
  BorderStyle, WidthType, ShadingType, PageNumber, PageBreak,
  TableOfContents, LevelFormat, TabStopType, TabStopPosition, ExternalHyperlink,
  PageOrientation
} = require("docx");

// 路径一律相对脚本所在目录，避免写入任何本机绝对路径
const screenshotsDir = process.env.SHOTS_DIR || path.join(__dirname, "screenshots", "new");
const outputPath = process.env.OUT_DOCX || path.join(__dirname, "AI+X项目报告_卫星轨道模拟与碰撞预警系统.docx");

function loadImage(name) {
  const fp = path.join(screenshotsDir, name);
  if (!fs.existsSync(fp)) {
    console.log(`WARNING: Image not found: ${fp}`);
    return null;
  }
  return fs.readFileSync(fp);
}

const images = {
  mainWindow: loadImage("01_main_window_empty.png"),
  addIss: loadImage("02_add_iss_satellite.png"),
  addTiangong: loadImage("03_add_tiangong_satellite.png"),
  summary: loadImage("04_simulation_complete_summary.png"),
  orbit3d: loadImage("05_3d_orbit_view.png"),
  ground: loadImage("06_ground_track_view.png"),
  distance: loadImage("07_distance_analysis.png"),
  multiList: loadImage("08_multi_satellite_list.png"),
  multiOrbit: loadImage("09_multi_orbit_simulation.png"),
};

const A4_WIDTH = 11906;
const A4_HEIGHT = 16838;
const MARGIN = 1440;
const CONTENT_WIDTH = A4_WIDTH - 2 * MARGIN;

const border = { style: BorderStyle.SINGLE, size: 1, color: "BBBBBB" };
const borders = { top: border, bottom: border, left: border, right: border };
const cellMargins = { top: 80, bottom: 80, left: 120, right: 120 };

function heading1(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_1,
    spacing: { before: 360, after: 240 },
    children: [new TextRun({ text, font: "Microsoft YaHei", size: 32, bold: true, color: "1A3C6D" })],
  });
}

function heading2(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_2,
    spacing: { before: 280, after: 180 },
    children: [new TextRun({ text, font: "Microsoft YaHei", size: 28, bold: true, color: "2B579A" })],
  });
}

function heading3(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_3,
    spacing: { before: 200, after: 120 },
    children: [new TextRun({ text, font: "Microsoft YaHei", size: 24, bold: true, color: "3A6DB5" })],
  });
}

function bodyPara(text, indent = false) {
  return new Paragraph({
    spacing: { after: 80, line: 360 },
    indent: indent ? { firstLine: 480 } : undefined,
    children: [new TextRun({ text, font: "SimSun", size: 24, color: "333333" })],
  });
}

function bodyParaRun(runs, indent = true) {
  return new Paragraph({
    spacing: { after: 80, line: 360 },
    indent: indent ? { firstLine: 480 } : undefined,
    children: runs,
  });
}

function imagePara(imgData, caption, imgWidth = CONTENT_WIDTH - 200) {
  const elems = [];
  if (imgData) {
    const scale = imgWidth / 440;
    elems.push(new ImageRun({
      type: "png",
      data: imgData,
      transformation: { width: imgWidth, height: Math.round(330 * scale) },
      altText: { title: caption, description: caption, name: caption },
    }));
  }
  elems.push(new TextRun({ text: "", break: 1 }));
  elems.push(new TextRun({ text: caption, font: "Microsoft YaHei", size: 18, color: "666666", italics: true }));
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 160, after: 200 },
    children: elems,
  });
}

function bulletItem(text) {
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { after: 60, line: 340 },
    children: [new TextRun({ text, font: "SimSun", size: 24, color: "333333" })],
  });
}

function numberItem(text) {
  return new Paragraph({
    numbering: { reference: "numbers", level: 0 },
    spacing: { after: 60, line: 340 },
    children: [new TextRun({ text, font: "SimSun", size: 24, color: "333333" })],
  });
}

function simpleTable(headers, rows, colWidths) {
  const headerRow = new TableRow({
    tableHeader: true,
    children: headers.map((h, i) => new TableCell({
      borders,
      width: { size: colWidths[i], type: WidthType.DXA },
      shading: { fill: "1A3C6D", type: ShadingType.CLEAR },
      margins: cellMargins,
      children: [new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [new TextRun({ text: h, font: "Microsoft YaHei", size: 20, bold: true, color: "FFFFFF" })]
      })]
    }))
  });

  const dataRows = rows.map(row => new TableRow({
    children: row.map((cell, i) => new TableCell({
      borders,
      width: { size: colWidths[i], type: WidthType.DXA },
      margins: cellMargins,
      children: [new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [new TextRun({ text: cell, font: "SimSun", size: 20, color: "333333" })]
      })]
    }))
  }));

  return new Table({
    width: { size: CONTENT_WIDTH, type: WidthType.DXA },
    columnWidths: colWidths,
    rows: [headerRow, ...dataRows],
  });
}

// ==================== BUILD DOCUMENT ====================

const sectionProps = {
  page: {
    size: { width: A4_WIDTH, height: A4_HEIGHT },
    margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 },
  },
};

// ---- Cover Page ----
const coverChildren = [];
for (let i = 0; i < 6; i++) coverChildren.push(new Paragraph({ spacing: { after: 200 }, children: [] }));

coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 200 },
  children: [new TextRun({ text: "北 京 航 空 航 天 大 学", font: "Microsoft YaHei", size: 36, bold: true, color: "1A3C6D" })],
}));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 400 },
  children: [new TextRun({ text: "AI+X  创 意 项 目 报 告", font: "Microsoft YaHei", size: 44, bold: true, color: "1A3C6D" })],
}));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 100 },
  border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: "1A3C6D", space: 8 } },
  children: [],
}));
coverChildren.push(new Paragraph({ spacing: { after: 300 }, children: [] }));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 100 },
  children: [new TextRun({ text: "卫星轨道模拟与碰撞预警系统", font: "Microsoft YaHei", size: 40, bold: true, color: "C0392B" })],
}));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 100 },
  children: [new TextRun({ text: "Satellite Orbit Simulation & Collision Warning System", font: "Arial", size: 24, italics: true, color: "666666" })],
}));
coverChildren.push(new Paragraph({ spacing: { after: 400 }, children: [] }));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 60 },
  children: [new TextRun({ text: "课程名称：人工智能导论", font: "Microsoft YaHei", size: 24, color: "333333" })],
}));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 60 },
  children: [new TextRun({ text: "项目类型：程序开发（Python）", font: "Microsoft YaHei", size: 24, color: "333333" })],
}));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 60 },
  children: [new TextRun({ text: "代码规模：1849 行", font: "Microsoft YaHei", size: 24, color: "333333" })],
}));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 200 },
  children: [new TextRun({ text: "使用AI工具：Claude、DeepSeek、Kimi、通义千问", font: "Microsoft YaHei", size: 24, color: "333333" })],
}));
coverChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 60 },
  children: [new TextRun({ text: "2025年5月", font: "Microsoft YaHei", size: 24, color: "666666" })],
}));

// ---- TOC ----
const tocChildren = [];
tocChildren.push(new Paragraph({
  alignment: AlignmentType.CENTER,
  spacing: { after: 300 },
  children: [new TextRun({ text: "目  录", font: "Microsoft YaHei", size: 36, bold: true, color: "1A3C6D" })],
}));
tocChildren.push(new TableOfContents("Table of Contents", { hyperlink: true, headingStyleRange: "1-3" }));

// ---- Chapter 1: 创意背景 ----
const ch1 = [];
ch1.push(heading1("一、创意背景"));
ch1.push(heading2("1.1 航天器轨道力学的重要性"));
ch1.push(bodyPara("航天器怎么飞、往哪飞、飞多快——这些问题的答案都在轨道力学里。从1957年\"斯普特尼克1号\"上天到现在，每一次发射任务都离不开轨道计算。空间站怎么维持在400公里高度，导航卫星怎么排成星座，探测器怎么借力飞向火星，靠的都是同一套轨道动力学原理。"));
ch1.push(bodyPara("联合国外空司的数据显示，到2024年底，天上跑着的卫星已经超过一万颗，光SpaceX的星链就占了五千多颗。这么多东西挤在近地轨道上，撞上的风险不是开玩笑的。2009年俄罗斯的Cosmos-2251撞上美国的Iridium-33，碎渣到现在还在威胁其他航天器。所以轨道模拟和碰撞预警这件事，不只是一个练习题——它确实有用。"));
ch1.push(bodyPara("航天动力学是专业课里的硬骨头。开普勒方程、坐标变换、轨道摄动，这些东西推公式的时候还好，真要在脑子里想出卫星在三维空间里怎么转，就不那么容易了。课本上的公式推了一大堆，但缺一个能让人直观看到的东西。于是就有了这个想法：能不能自己写一个工具，把参数调进去就能看到轨道长什么样？"));

ch1.push(heading2("1.2 用AI写工程代码靠谱吗"));
ch1.push(bodyPara("这半年各种AI工具冒出来之后，一个很自然的问题是：它们能帮我们写工程代码吗？不是说写个网页、写个爬虫那种，而是涉及到公式推导、数值积分、坐标变换这种工程计算的代码。试过之后发现确实可以。你把轨道力学的公式扔给它，它能给出对应的Python实现，甚至能指出你可能弄错的符号。效率提升是实实在在的——以前自己翻书、查论文、写代码、调bug，现在大半时间省下来了。"));
ch1.push(bodyPara("这个项目说白了就是一次实验：用AI工具（Claude写主力代码，DeepSeek核对公式，Kimi查资料，通义千问给设计建议），配合航空航天专业课上学到的东西，能不能搞出一个真正能跑、能看、能用的轨道模拟程序。它不是在追什么\"AI赋能\"的口号，就是想看看这个东西在实践中到底能走多远。"));

ch1.push(heading2("1.3 为什么要做这个"));
ch1.push(bodyPara("具体来说，三个原因："));
ch1.push(numberItem("上课的时候老师画轨道图只能手绘，讲了半天轨道倾角、升交点进动，同学们还是不太能想象三维空间里的样子。有个能交互的工具会好很多。"));
ch1.push(numberItem("近地轨道越来越挤了。就算是做作业，如果能顺便搞清楚两颗卫星什么时候会靠得太近，也不算白做。"));
ch1.push(numberItem("平时用AI工具都是问问题、查资料，从来没有用它完整地开发过一个工程项目。借这个机会看看AI辅助写代码的上限在哪，踩过什么坑。"));

// ---- Chapter 2: 设计方案 ----
const ch2 = [];
ch2.push(heading1("二、设计方案"));
ch2.push(heading2("2.1 系统总体架构"));
ch2.push(bodyPara("整个程序拆成六个模块，每个只管自己那一摊事（整体界面见第四章的运行截图）。"));

ch2.push(simpleTable(
  ["模块名称", "文件名", "行数", "功能描述"],
  [
    ["轨道计算引擎", "orbit_core.py", "304", "开普勒方程求解、轨道要素转换、RK4/RK45数值积分、J2摄动与大气阻力模型"],
    ["可视化模块", "visualization.py", "239", "2D/3D轨道图绘制、地面轨迹投影、实时轨道动画"],
    ["GUI界面", "gui.py", "989", "tkinter图形界面、参数输入面板、matplotlib图表嵌入、菜单与文件操作"],
    ["碰撞预警", "collision.py", "137", "双星最小距离计算、碰撞风险评估、接近事件检测"],
    ["工具函数", "utils.py", "170", "物理常数定义、TLE数据解析、坐标转换、预设轨道参数"],
    ["主程序入口", "main.py", "10", "模块整合与程序启动"],
  ],
  [1800, 2400, 900, 4460]
));

ch2.push(new Paragraph({ spacing: { after: 120 }, children: [
  new TextRun({ text: "表1", font: "Microsoft YaHei", size: 18, bold: true, color: "333333" }),
  new TextRun({ text: "  系统模块划分（代码总计1849行）", font: "Microsoft YaHei", size: 18, color: "666666" }),
]}));

ch2.push(heading2("2.2 功能设计"));
ch2.push(bodyPara("一共五个功能模块，覆盖了从添加卫星到碰撞检测的完整流程："));

ch2.push(heading3("（1）轨道参数输入与管理"));
ch2.push(bodyPara("加卫星有两种方式。一种是选预设——系统内置了7种常见轨道：ISS、天宫、北斗MEO、GEO、闪电轨道、太阳同步轨道和星链。点一下就行，不用手动填参数。另一种是自己输入六根数（半长轴a、偏心率e、倾角i、升交点赤经Ω、近地点幅角ω、真近点角θ）。也支持导入NORAD发布的TLE格式文件，可以加载真实在轨卫星的数据。"));

ch2.push(heading3("（2）轨道传播与计算"));
ch2.push(bodyPara("内置两种算法。开普勒传播用解析法求解，牛顿迭代解开普勒方程，纯二体问题，跑得快，适合教学演示和短时间预测。数值传播用scipy的solve_ivp求解器，可以加上J2项和大气阻力，看轨道长期怎么漂移——升交点会西进，近地点会旋转，这些摄动效应都能算出来。"));

ch2.push(heading3("（3）多维度可视化展示"));
ch2.push(bodyPara("四类视图。2D投影三个平面（XY/XZ/YZ），3D轨道带地球模型可以拖拽旋转，地面轨迹看经纬度覆盖，还有两颗卫星之间的距离随时间变化曲线。图表用matplotlib画，嵌入在tkinter窗口里。"));

ch2.push(heading3("（4）碰撞预警与风险评估"));
ch2.push(bodyPara("两星之间逐时刻算距离，找到最接近点和最小距离。设了三级阈值：不到1公里标红色\"危险\"，1到10公里标橙色\"警告\"，10到50公里标黄色\"注意\"。顺带还做了连续接近事件检测和简化的碰撞概率。"));

ch2.push(heading3("（5）数据管理与导出"));
ch2.push(bodyPara("模拟配置可以存成JSON文件，下次直接加载回来。结果可以导出CSV，包含每个时刻每颗卫星的ECI位置和地理经纬度。"));

ch2.push(heading2("2.3 技术选型"));
ch2.push(bodyPara("Python 3.12 + 一堆标准库和科学计算库，没有额外装什么生僻的包："));
ch2.push(bulletItem("GUI：tkinter，Python自带的，不用额外装，Windows/Mac/Linux都能跑。"));
ch2.push(bulletItem("数值计算：NumPy管数组运算；SciPy的solve_ivp管常微分方程求解（自适应RK45）。"));
ch2.push(bulletItem("绑图：Matplotlib + mplot3d，通过FigureCanvasTkAgg嵌到tkinter窗口里。"));
ch2.push(bulletItem("数据：json存配置，csv导结果，datetime算时间，全是标准库。"));

ch2.push(heading2("2.4 轨道力学模型"));
ch2.push(bodyPara("几个关键的物理模型："));
ch2.push(bulletItem("开普勒方程（M = E - e·sinE）：牛顿迭代法求解，精度到1e-14，一般三五步就收敛了。"));
ch2.push(bulletItem("COE转RV：六根数通过3-1-3欧拉角旋转矩阵转成ECI坐标系下的位置和速度矢量。"));
ch2.push(bulletItem("J2摄动：地球不是完美球体，赤道鼓包对轨道有影响。公式是a_J2 = -1.5·J2·(μ/r²)·(Rₑ/r)²乘上方向因子，算出来升交点会慢慢漂。"));
ch2.push(bulletItem("大气阻力：用指数模型分7层高度区间拟合大气密度，再乘以阻力系数和面质比。低轨卫星受这个影响比较大。"));
ch2.push(bulletItem("坐标变换：ECI到ECEF到经纬度，中间要用格林尼治恒星时和地球自转矩阵，纬度用迭代法解。"));

// ---- Chapter 3: AI工具使用步骤 ----
const ch3 = [];
ch3.push(heading1("三、AI工具使用步骤"));
ch3.push(bodyPara("这个项目写了将近两千行代码，大概九成是靠AI生成的。但不是说把需求丢给它就完事了——每种工具用法不同，踩过不少坑。下面按工具分开记录。"));

ch3.push(heading2("3.1 Claude —— 主力写代码的"));
ch3.push(bodyPara("Claude包了绝大多数的代码。从搭框架到最后调bug，基本都靠它。"));
ch3.push(heading3("具体怎么用的"));
ch3.push(bulletItem("一开始只给了Claude一句话：\"帮我写一个卫星轨道模拟器，带GUI，用Python\"。它直接建议拆成六个模块，选tkinter+matplotlib+scipy，这个架构判断是对的。后面就没怎么改过结构。"));
ch3.push(bulletItem("算法部分是重点。把轨道力学课本上的公式逐段喂给它——开普勒方程、旋转矩阵、J2摄动加速度——要求它翻译成Python。它会写完代码顺带解释一步，这比自己翻书写要快得多。"));
ch3.push(bulletItem("GUI部分来回改了三四轮。先让它出第一版，跑起来看看哪里不对，截图发回去让它改。深色主题、标签页切换、卫星列表这些都是一轮一轮调出来的。单独的prompt很难一次到位。"));
ch3.push(bulletItem("联调的时候出了几个经典问题：scipy的solve_ivp需要指定t_eval否则返回稀疏解；matplotlib中文乱码要改rcParams；Tk图表更新后不刷新要手动调draw()。这些问题Claude基本每轮都能给出正确的修复方案。"));
ch3.push(heading3("感受"));
ch3.push(bodyPara("Claude对numpy、scipy这些科学计算库非常熟。轨道力学这种比较窄的领域它也懂，开普勒方程、J2公式随手就来。但如果完全放手让它自己写，代码会有\"AI味\"——过度注释、变量命名啰嗦、喜欢加不必要的try-except。最好的用法是把框架定好，让它填充具体实现。"));

ch3.push(heading2("3.2 DeepSeek —— 负责核对公式"));
ch3.push(bodyPara("DeepSeek拿来当\"第二审稿人\"。Claude写了算法，丢给DeepSeek看一下有没有公式错误。"));

ch3.push(heading3("具体怎么用的"));
ch3.push(bulletItem("最开始我自己写了个RK4积分器，DeepSeek看了之后建议直接用scipy的solve_ivp。它详细解释了rtol和atol怎么影响轨道长期传播精度，说服我换掉了自己的实现。"));
ch3.push(bulletItem("ECI转ECEF的矩阵、GMST计算公式、迭代法解大地纬度——这些比较绕的部分代码写完都发给了DeepSeek确认。它真的找出了一个符号错误（GMST的高阶项系数我少了个负号）。"));
ch3.push(bulletItem("J2公式最坑。z分量的系数是3-5(z/r)²，我一开始写成了1-5(z/r)²。DeepSeek从球谐展开的原始形式开始推，一步步指出来哪里不对。如果不是它，这个bug藏在代码里根本发现不了，因为跑出来的轨道看起来也\"差不多对\"。"));
ch3.push(heading3("感受"));
ch3.push(bodyPara("DeepSeek在数学推导上比Claude严谨。Claude擅长\"帮你写出来\"，DeepSeek擅长\"帮你验证对不对\"。两个配合着用的效果比单独用任何一个都强。顺序是：Claude写代码→DeepSeek审公式→发现问题丢回给Claude修。"));

ch3.push(heading2("3.3 Kimi —— 查资料用的"));
ch3.push(bodyPara("Kimi干了最多的是文献和参数查询，它支持长文本，适合查专业资料。"));

ch3.push(heading3("具体怎么用的"));
ch3.push(bulletItem("问了开普勒方程的牛顿迭代法为什么不收敛的情况，Kimi给了详细的收敛性分析和初值选择建议。"));
ch3.push(bulletItem("确认了一堆物理常数的精确值：μ=3.986004418×10¹⁴ m³/s²，J2=1.08262668×10⁻³，ω=7.2921159×10⁻⁵ rad/s。这些数字差一位小数结果就不一样。"));
ch3.push(bulletItem("查了ISS、天宫、北斗三号、星链的实际轨道高度和倾角，用来验证系统预设参数合不合理。还找到NORAD的TLE格式说明，照着它实现了TLE解析。"));
ch3.push(bulletItem("顺便了解了一下星链星座的构型——不是单层而是分了几个壳层，第一层在550km左右。这个信息被放进了预设轨道库的描述里。"));
ch3.push(heading3("感受"));
ch3.push(bodyPara("Kimi搜中文资料的能力明显好于英文工具。轨道动力学这种中文学术术语比较多的领域，用Kimi比用英文搜索效率高。但它有时候会编造参考文献，所以关键的公式和数据我都交叉验证了。"));

ch3.push(heading2("3.4 通义千问 —— UI设计给了些建议"));
ch3.push(bodyPara("可视化方案和UI布局上参考了通义千问的一些建议。它的中文审美理解还不错，但在技术细节上不如前两个。"));

ch3.push(heading3("具体怎么用的"));
ch3.push(bulletItem("问了怎么在tkinter里合理地放多个matplotlib图表，它给了分标签页（Notebook）的方案。这个建议确实实用，比把所有图塞在一个界面里清爽很多。"));
ch3.push(bulletItem("配色上它建议用深蓝背景（#1a1a2e）搭高对比度的彩色轨道线，说是\"航天风格\"。跑起来确实好看，就沿用了。"));
ch3.push(bulletItem("地面轨迹图的一些细节——起点标圈、终点标方框、跨180°经线时自动处理——也是它提的。"));
ch3.push(heading3("感受"));
ch3.push(bodyPara("通义千问在设计建议上比技术实现上靠谱。有些回答比较虚，AI味重，得自己筛选哪些建议能用。中文字体在matplotlib里的配置问题是它提示我去解决的。"));

// ---- Chapter 4: 运行效果展示 ----
const ch4 = [];
ch4.push(heading1("四、运行效果展示"));
ch4.push(bodyPara("在Windows 11上跑了完整的功能测试，下面9张截图记录了从打开程序到多星模拟的全过程。"));

ch4.push(heading2("4.1 程序启动与主界面"));
ch4.push(bodyPara("图1是一打开的样子。深蓝底色的窗口，左边是控制面板分三块——预设选择、自定参数、模拟设置，右边是空白的图表区。顶上菜单栏有文件、模拟、视图、帮助，底栏显示\"就绪\"。等用户添加卫星之后才有东西可看。"));
ch4.push(imagePara(images.mainWindow, "图1  程序启动初始界面（深色主题，左侧控制面板+右侧显示区）"));

ch4.push(heading2("4.2 添加卫星——预设轨道库"));
ch4.push(bodyPara("图2是选好ISS预设后点添加的结果。下拉框选了\"国际空间站 ISS (~400km LEO)\"，右侧的自定参数面板会自动填上对应的六根数，下面还带一段轨道说明。点了添加后，ISS出现在左下角的卫星列表里（树形表显示名字、半长轴、偏心率、倾角），状态栏也跳成\"已添加: ISS\"。"));
ch4.push(imagePara(images.addIss, "图2  添加ISS国际空间站卫星（预设轨道选择+参数自动填充）"));

ch4.push(heading2("4.3 多卫星管理"));
ch4.push(bodyPara("图3是在ISS基础上又加了天宫CSS。列表里现在两条记录——蓝色ISS半长轴6786km倾角51.64°，红色Tiangong半长轴6768km倾角41.5°。两个空间站的轨道高度差不多，但倾角差了10度，后面看轨道图的时候能清楚看出区别。底栏计数变成了2。"));
ch4.push(imagePara(images.addTiangong, "图3  添加天宫CSS空间站（双卫星列表管理）"));

ch4.push(heading2("4.4 模拟运行——综合视图"));
ch4.push(bodyPara("图4是模拟跑完之后切到\"综合视图\"标签页的效果。设了6小时模拟、60秒步长，开了J2摄动。综合视图是2×2布局：左上是3D轨道（蓝线ISS红线天宫，中间浅蓝球是地球），右上是XY平面投影，左下是XZ平面投影，右下是参数面板列着两颗星的所有轨道根数。底栏显示\"模拟完成 | 2颗卫星 | 6h共361步 | J2=On\"。"));
ch4.push(imagePara(images.summary, "图4  模拟运行完成——综合视图（3D轨道+2D投影+参数面板）"));

ch4.push(heading2("4.5 3D轨道交互视图"));
ch4.push(bodyPara("图5是\"3D轨道视图\"标签页，全屏3D坐标系。可以看到ISS的轨道面（51.64°倾角）和天宫的轨道面（41.5°倾角）掰开了一个角度。鼠标能拖拽旋转、滚轮缩放，随便换角度看。左上角工具栏可以缩放、平移、保存图片。蓝色和红色的轨道圈都贴着中间的半透明地球模型。"));
ch4.push(imagePara(images.orbit3d, "图5  3D轨道交互视图（ISS蓝色+天宫红色，含地球模型）"));

ch4.push(heading2("4.6 地面轨迹视图"));
ch4.push(bodyPara("图6切到\"地面轨迹\"标签页，显示两颗卫星在地球表面的经纬度投影。蓝色ISS轨迹覆盖了南北纬约51.6°，红色天宫覆盖约41.5°，恰好对应各自的轨道倾角。起点的圆圈和终点的方框标得很清楚。右侧图例一目了然。"));
ch4.push(imagePara(images.ground, "图6  地面轨迹视图（ISS蓝色+天宫红色，经纬度投影）"));

ch4.push(heading2("4.7 碰撞预警——距离分析"));
ch4.push(bodyPara("图7是点了\"碰撞检测\"之后的效果。弹出了一个评估报告窗口，表格里列着两颗星的最小距离、风险等级和发生时间。程序自动切到\"距离分析\"标签页，画出了两颗星之间距离随时间变化的曲线，橙色虚线是50km预警线，红点标出了最近的位置。本场景中ISS和天宫差着几百公里，风险等级是\"安全（SAFE）\"。"));
ch4.push(imagePara(images.distance, "图7  碰撞预警——距离分析（双星距离曲线+风险评估弹窗）"));

ch4.push(heading2("4.8 多轨道类型添加"));
ch4.push(bodyPara("图8是继续加了北斗MEO和闪电轨道之后的卫星列表。现在清单一共4颗：两颗LEO近圆（ISS、天宫），一颗MEO近圆（北斗，半长轴27906km，约LEO的4倍），一颗大椭圆闪电轨道（偏心率0.74）。不用看图表，光看列表里这几行数字就能感受到轨道类型的差异有多大。"));
ch4.push(imagePara(images.multiList, "图8  多卫星管理（4颗不同类型轨道卫星的列表视图）"));

ch4.push(heading2("4.9 多轨道综合模拟"));
ch4.push(bodyPara("图9是4颗星一起跑的综合视图。不同轨道的尺度对比特别直观——LEO轨道紧挨着地球，北斗MEO是个大圆圈，闪电轨道拉出一个长椭圆，远地点快怼到画面边缘了（近40000km）。XY和XZ两个投影面里四种轨道线同时呈现，同时跑、同时画。左下地面轨迹能看到不同倾角对应的纬度覆盖差异，右下参数面板列出了全部四颗星的详细数据。"));
ch4.push(imagePara(images.multiOrbit, "图9  多轨道综合模拟结果（ISS+天宫+北斗MEO+闪电轨道共4星对比）"));

// ---- Chapter 5: 项目总结 ----
const ch5 = [];
ch5.push(heading1("五、项目总结"));
ch5.push(heading2("5.1 做完之后的感觉"));
ch5.push(bodyPara("回头想，这个项目几个收获："));
ch5.push(numberItem("对轨道力学的理解比单纯做作业深入了很多。以前背公式考试就过了，现在公式变成代码一行一行跑出来，哪一步数据不对马上就发现。课本上的J2摄动说\"升交点会进动\"，程序跑出来肉眼看到轨道面真的在慢慢转，这种感觉是看书得不到的。"));
ch5.push(numberItem("和AI协作这件事，比想象的难，也比想象的简单。难在第一次用不熟，prompt写得太笼统出来的代码基本要重写；简单在熟悉之后——把需求拆细、一次只让它做一件事、跑完验证再给下一步——效率能翻好几倍。1849行代码自己手写大概要做一两周，最后实际花了大概两天。"));
ch5.push(numberItem("写GUI比写算法麻烦。轨道计算的逻辑是明确的，但让tkinter里的图表刷新、标签页切换、按钮响应都正常工作，花的调试时间比算法部分多得多。matplotlib嵌在tkinter里的后端问题（Tk vs Agg）、中文字体缺字问题，解决起来全是Google+AI反复试出来的，没有一步到位的方案。"));
ch5.push(numberItem("跨学科的思路。以前觉得AI和航天是两个完全不同的赛道。做完这个发现，AI能做的事比想象的多——但它擅长的是\"实现\"，不是\"设计\"。说清楚要做什么、怎么验证、什么算对，这是人的事。把它当成一个打字飞快的助手用，比把它当成万能答案机靠谱得多。"));

ch5.push(heading2("5.2 四个AI工具实际用下来的对比"));
ch5.push(bodyPara("跑完全程之后对这几个工具的差别有了很具体的感受："));
ch5.push(simpleTable(
  ["AI工具", "核心优势", "适用场景", "评分"],
  [
    ["Claude", "代码能力强，工程化思路清晰", "主力写代码、搭架构", "★★★★★"],
    ["DeepSeek", "数学推导严谨，会主动指出公式错误", "验证算法、核对推导", "★★★★☆"],
    ["Kimi", "中文资料搜索最好，长文本支持好", "查文献、确认参数", "★★★★☆"],
    ["通义千问", "设计建议实用，中文交流顺畅", "UI方案咨询", "★★★☆☆"],
  ],
  [1800, 3400, 2400, 1400]
));
ch5.push(new Paragraph({ spacing: { after: 120 }, children: [
  new TextRun({ text: "表2", font: "Microsoft YaHei", size: 18, bold: true, color: "333333" }),
  new TextRun({ text: "  AI工具使用感受", font: "Microsoft YaHei", size: 18, color: "666666" }),
]}));
ch5.push(bodyPara("这四个工具分开用效果一般，配合起来就好很多。我的流程基本固定了：Claude写代码→DeepSeek审算法→Kimi补资料→通义千问提UI意见。这个流水线比任何一个单打独斗都靠谱。"));
ch5.push(bodyPara("但有一说一，AI工具是\"辅助\"不是\"替代\"这件事在这项目里体会很深。它写出来的代码第一版能跑的概率不到一半，需要自己看懂然后指挥它改。如果自己完全不懂轨道力学和Python，它写出来的bug你根本看不出来。说白了，AI降低了从想法到代码的成本，但没降低理解问题本质的难度。"));

ch5.push(heading2("5.3 还能怎么改进"));
ch5.push(bodyPara("时间有限，有些地方做了但不够好，列在这里："));
ch5.push(numberItem("摄动力不全：目前只有J2和简化的阻力，日月引力、太阳光压、高阶引力场（J3、J4）都没加。后面如果能接上poliastro或astropy这种专业库，精度能上一个量级。"));
ch5.push(numberItem("TLE要从Space-Track自动拉数据：现在是手动下载文件导入的。Celestrak有公开API，直接请求更新多省事。"));
ch5.push(numberItem("碰撞概率算得太粗糙：位置误差椭球体没考虑，协方差传播没做。要真用来评估风险，这个必须改。"));
ch5.push(numberItem("地球太丑了：现在就是个蓝色球。如果能贴上Blue Marble纹理、加上海岸线（cartopy就很好用），观感能上一个档次。"));
ch5.push(numberItem("跑久了会慢：模拟跨度拉长到几个月的时候，solve_ivp要跑好几分钟。换成变步长策略或者并行能快一些。"));

// ---- Chapter 6: 参考文献 ----
const ch6 = [];
ch6.push(heading1("六、参考文献"));
ch6.push(numberItem("Vallado D A. Fundamentals of Astrodynamics and Applications (4th Edition)[M]. Microcosm Press, 2013."));
ch6.push(numberItem("Bate R R, Mueller D D, White J E. Fundamentals of Astrodynamics[M]. Dover Publications, 1971."));
ch6.push(numberItem("Curtis H D. Orbital Mechanics for Engineering Students (4th Edition)[M]. Butterworth-Heinemann, 2020."));
ch6.push(numberItem("Montenbruck O, Gill E. Satellite Orbits: Models, Methods and Applications[M]. Springer, 2000."));
ch6.push(numberItem("NASA. Spacecraft Orbit Determination and Analysis (SP-33). Goddard Space Flight Center."));
ch6.push(numberItem("Kelso T S. NORAD Two-Line Element Set Format. Celestrak, 2024."));
ch6.push(numberItem("Virtanen P, et al. SciPy 1.0: Fundamental Algorithms for Scientific Computing in Python[J]. Nature Methods, 2020, 17: 261-272."));
ch6.push(numberItem("Hunter J D. Matplotlib: A 2D Graphics Environment[J]. Computing in Science & Engineering, 2007, 9(3): 90-95."));


// ==================== ASSEMBLE DOCUMENT ====================

const doc = new Document({
  styles: {
    default: { document: { run: { font: "SimSun", size: 24 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 32, bold: true, font: "Microsoft YaHei", color: "1A3C6D" },
        paragraph: { spacing: { before: 360, after: 240 }, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 28, bold: true, font: "Microsoft YaHei", color: "2B579A" },
        paragraph: { spacing: { before: 280, after: 180 }, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 24, bold: true, font: "Microsoft YaHei", color: "3A6DB5" },
        paragraph: { spacing: { before: 200, after: 120 }, outlineLevel: 2 } },
    ]
  },
  numbering: {
    config: [
      { reference: "bullets",
        levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 720, hanging: 360 } } } }] },
      { reference: "numbers",
        levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 720, hanging: 360 } } } }] },
    ]
  },
  sections: [
    {
      properties: sectionProps,
      children: coverChildren,
    },
    {
      properties: sectionProps,
      headers: {
        default: new Header({ children: [
          new Paragraph({
            alignment: AlignmentType.RIGHT,
            border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: "CCCCCC", space: 4 } },
            children: [new TextRun({ text: "AI+X创意项目报告", font: "Microsoft YaHei", size: 16, color: "999999", italics: true })],
          })
        ]}),
      },
      footers: {
        default: new Footer({ children: [
          new Paragraph({
            alignment: AlignmentType.CENTER,
            border: { top: { style: BorderStyle.SINGLE, size: 2, color: "CCCCCC", space: 4 } },
            children: [
              new TextRun({ text: "- ", font: "Arial", size: 16, color: "999999" }),
              new TextRun({ children: [PageNumber.CURRENT], font: "Arial", size: 16, color: "999999" }),
              new TextRun({ text: " -", font: "Arial", size: 16, color: "999999" }),
            ],
          })
        ]}),
      },
      children: [
        ...tocChildren,
        new Paragraph({ children: [new PageBreak()] }),
        ...ch1,
        new Paragraph({ children: [new PageBreak()] }),
        ...ch2,
        new Paragraph({ children: [new PageBreak()] }),
        ...ch3,
        new Paragraph({ children: [new PageBreak()] }),
        ...ch4,
        new Paragraph({ children: [new PageBreak()] }),
        ...ch5,
        new Paragraph({ children: [new PageBreak()] }),
        ...ch6,
      ],
    },
  ],
});

Packer.toBuffer(doc).then(buffer => {
  fs.writeFileSync(outputPath, buffer);
  console.log("Report generated: " + outputPath);
  console.log("File size: " + (buffer.length / 1024).toFixed(1) + " KB");
}).catch(err => {
  console.error("Error:", err.message);
  process.exit(1);
});
