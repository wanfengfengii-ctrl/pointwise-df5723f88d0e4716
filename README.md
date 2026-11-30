# 桥湾社区口述史馆校读工作台

馆内用两份导览校样试读不同讲解顺序。采录员登记分段原录，编校员按顺序摘录并冻结，志愿者逐行写校记并交卷，馆员采纳正式校记、签出导览定稿并核回出处。

## 运行

使用 Python 3.11 标准库和本机 SQLite。在项目根目录执行。

```sh
python3 -B -m web.app serve --db bay.sqlite --sample --reader mei
```

打开终端打印的本机地址，从 BAY 批次领取 A、B。A 采用 R7 的第三、四行及 R9 的第一行，B 采用 R7 的第一、二行。可在不同标签页保留两张原稿表单。先从 B 领取匿名出处，再给 A 写校记并交卷。用 A 的「办理出处与署名」表单填写自选揭名号。此时 R9 的署名和匿名出处可读，R7 的署名待揭。交 B 后，从原号页按「按原号续办」。

志愿者监听器由本机操作者指定一名校读员。馆员使用独立的本机监听器和相同数据库。馆员操作与数据库文件由本机可信操作者管理。

```sh
python3 -B -m web.app serve --db bay.sqlite --desk --port 8081
python3 -B -m web.app demo
python3 -B check_project.py
```

在馆员台用 A 查正式校记，选择校记并填写定稿号，然后按原号核回。demo 在临时库演示样例编排、两次发页和定稿快照。`check_project.py` 由运行平台提供，运行完整原回归。在独立导出的源码中也可直接执行 `python3 -B -m unittest discover -s tests -t .`。

## 原录、校样和定稿的 Python 接口

用 `storage.connect(path)` 打开数据库，再调用 `web.app.initialize(db, sample=False)` 创建表。`sample=True` 或 `init --db bay.sqlite --sample` 会补齐尚未登记的样例。初始化保留已有录音、编排与校读业务。若已有原录无法满足缺失样例的摘录要求，冻结该稿时报错，先前数据保留。

- `source.catalog.record(db, recording, segments, credit_id, credit_name)` 接受如 `[("s1", ["原录首行", "原录次行"])]` 的有序片段。片段号在每件录音内唯一，文本行非空。录音号重复抛出 `DuplicateRecording`。返回值包含修订号、原录顺序和署名。`get_source(db, revision)` 回查冻结修订。
- `proof.freeze.freeze(db, proof, batch, excerpts)` 接受 `proof.ranges.ExcerptRange(revision, start, stop)` 的有序序列。原录位置以同一修订展开后的文本行计，零基、左闭右开。空、越界、未知修订或重复稿号失败，已有批次成员保持原样。`get_proof` 返回冻结稿，`proof.batches.list_batch_proofs` 按入批顺序列稿。展示行号从 1 起，原录位置的结构化值从 0 起。
- `edition.notes.list_candidates(db, proof)` 按校样行和校记号列出已交原校记。`edition.seal.seal(db, number, proof, identifiers=())` 封存定稿。每行先排基准文字，再按稳定校记号排所采附注。空选择只封存基准稿。所选校记须全部来自该稿正式交卷。`edition.history.get_history(db, number)` 回查同一快照，后续编排和签出不改变旧号。

## 浏览器接口

身份来自志愿者监听器的启动配置。所有 POST 使用原生 `application/x-www-form-urlencoded`。表单的页绑定适用于其原稿号和校读员。稿号、批次、录音号及各类公开号码使用以字母或数字开头的短 ASCII 标识。

| 入口 | 字段和结果 |
| --- | --- |
| `GET /?batch=BAY` | 批次稿单，按编排顺序 |
| `GET /sheet?proof=A` | 领指定冻结校样，返回原页表单。重复领稿沿用原绑定 |
| `POST /note` | `reader`、`proof`、`token`、`action=note`、`line`、`text`，保存后返回原稿 |
| `POST /submit` | `reader`、`proof`、`token`、`action=submit`，交卷并固定校记，原页可重投 |
| `POST /reveal` | `number`、`proof`、`mode`、可重复的 `line`。模式为 `source`、`credit` 或 `both`。省略行号等同请求全稿，按冻结行序办理。每录音的署名在同次请求中只列一次。 |
| `GET /reveal?number=Q1` | 按原号查已发片段和剩余状态。待揭页可用同号同参表单续办。 |
| `GET /candidates?proof=A` | 馆员查看可采原校记和签出表单 |
| `POST /seal` | 馆员提交 `number`、`proof` 和零个或多个 `note_id`，返回定稿页 |
| `GET /history?number=E1` | 馆员按号查回固定正文、校记及逐行出处 |

交卷和正式发页在各自的数据库事务中成立。志愿者已收到的关联按人累计，只有经相同录音衔接的稿件出处和署名构成归属。匿名出处先裁决，仍具风险的片段等待；片段写入后才发送页面。GET 查回结果不触发新的发页。用 POST 同参续办只会追加现在可发的片段。异参使用已占用的原号返回 409。未知稿和未知定稿返回 404，原页不符返回 403，非法输入返回 400，已交后写校记返回 409。
