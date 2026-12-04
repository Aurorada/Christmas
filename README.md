# Christmas Desktop

一个使用 **Python + PyQt5** 制作的桌面圣诞树动画挂件。窗口无边框、背景逐像素透明，适合放在 Windows 桌面上持续运行。

## 功能

- 暗灰蓝柔光背景，边缘自然融入桌面
- 白色飘雪与错相呼吸彩灯
- 树顶暖黄色光晕、树下浅青蓝积雪光
- 圣诞老人驾驶驯鹿雪橇绕树一圈半
- 雪橇在树前停稳，圣诞老人提着礼物袋下车
- 走到树下停留、挥手，再返回雪橇
- 飞行、空雪橇和上车阶段使用统一的矢量绘制
- 支持拖动、暂停、重新开始动画和退出

## 项目文件

```text
├─ christmas_desktop.py   # 主程序
├─ tree.png               # 圣诞树透明素材，必须保留
├─ requirements.txt       # Python 依赖
├─ README.md              # 项目说明
└─ .gitignore             # Git 忽略配置
```

> 请将最终版 `christmas_desktop_v7.py` 重命名为 `christmas_desktop.py`。
> 主程序与 `tree.png` 必须放在同一目录。当前版本不再使用 `santa.png`。

## 环境要求

- Windows 10 / 11
- Python 3.9 或更高版本（已在 Python 3.10 环境中开发）
- PyQt5 5.15

## 安装与运行

在项目目录打开终端：

```powershell
python -m pip install -r requirements.txt
python christmas_desktop.py
```

如果清华镜像返回 403，可临时使用官方 PyPI：

```powershell
python -m pip install -r requirements.txt -i https://pypi.org/simple
```

也可以使用阿里云镜像：

```powershell
python -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
```

## 操作

| 操作 | 功能 |
| --- | --- |
| 左键拖动 | 移动桌面挂件 |
| 右键 → 暂停 / 继续 | 暂停或恢复动画 |
| 右键 → 立即圣诞飞行 | 从头播放绕树、下车和上车场景 |
| 右键 → 退出 | 关闭程序 |

## 动画流程

1. 圣诞老人驾驶雪橇绕树一圈。
2. 再绕树半圈，停在树前。
3. 雪橇固定不动，圣诞老人下车，雪橇保持空座。
4. 圣诞老人提着礼物袋走向树下，停留并挥手。
5. 返回雪橇，上车后保持坐姿。
6. 稍作停留，开始下一轮。

## 开发

本项目主要使用 Qt 的 `QImage`、`QPainter` 和 `QTimer` 完成透明窗口、矢量绘制和动画刷新，不依赖浏览器或原生 `UpdateLayeredWindow`。

修改代码后，可提交并推送：

```powershell
git add christmas_desktop.py tree.png requirements.txt README.md .gitignore
git commit -m "Update Christmas desktop animation"
git push
```

## 常见问题

### 提示找不到 `tree.png`

确认 `tree.png` 与 `christmas_desktop.py` 位于同一目录，并重新下载素材。

### 程序没有显示

先检查终端是否有报错，并确认 PyQt5 安装成功：

```powershell
python -c "import PyQt5; print('PyQt5 安装成功')"
```

### 动画暂停了

在挂件上点击右键，选择“暂停 / 继续”或“立即圣诞飞行”。
