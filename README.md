# Shadowrocket rules for this device

 

## 输出

| 文件 | 在 Shadowrocket 中的策略 | 来源/用途 |
|---|---|---|
| `rules/ads.list` | `REJECT` | v2fly 广告/跟踪域名，排除国内 App 品牌；保留个人配置中选定的国际跟踪拦截。Apple Intelligence / Private Relay 域名有排除项。IP 规则只保留阿里云和腾讯的 HTTPDNS 地址。 |
| `rules/gv.list` | `GVOICE` | Google Voice 上游加个人配置域名。 |
| `rules/gemini.list` | `GEMINI` | VPSDance、v2fly、Blackmatrix7 和个人 Gemini 服务域名。 |
| `rules/youtube.list` | `PROXY` | v2fly `youtube`：YouTube 网站、App、视频 CDN（googlevideo）和图片（ytimg、ggpht）。放在 google 之前，YouTube 不跟随 GOOGLE 组。 |
| `rules/google.list` | `GOOGLE` | v2fly、Blackmatrix7 和个人 Google 关键词规则。 |
| `rules/apple-ai.list` | `PROXY` | RocM301 Apple-AI、v2fly Apple Intelligence 和个人 Private Relay 域名。放在 Apple 直连规则之前。 |
| `rules/apple.list` | `DIRECT` | v2fly `apple`（剔除 `beats` 里的仿品/促销站，只留官方 Beats 站点）、Blackmatrix7 `Apple`，以及从原 `Apple_Domain` 挑出的真实 Apple 端点和个人域名/IP。 |
| `rules/claude.list` | `CLAUDE` | VPSDance、v2fly、Blackmatrix7 和原配置中 Claude 的服务依赖。原配置明确把 Stripe、Intercom 等共享服务路由给 CLAUDE，因此保留。 |
| `rules/openai.list` | `OPENAI` | VPSDance、v2fly 和原配置中的 OpenAI 域名/IP。 |
| `rules/bilibili.list` | `DIRECT` | v2fly、Blackmatrix7 和个人 Bilibili 域名。过滤国内游戏、漫画、支付等独立子服务；保留国际版及 Bilibili 共享域名/CDN。 |
| `rules/instagram.list` | `INSTAGRAM` | v2fly `instagram` 加原配置的 Instagram 规则。 |
| `rules/threads.list` | `THREADS` | v2fly `threads`。 |
| `rules/facebook.list` | `FACEBOOK` | v2fly `facebook`（不含 WhatsApp、Messenger）。含 Instagram/Threads 也会用到的 `fbcdn` 图片 CDN。 |
| `rules/x.list` | `X` | v2fly `x`：X/Twitter 和 xAI Grok。 |
| `rules/telegram.list` | `TELEGRAM` | v2fly `telegram` 加原配置的 Telegram 域名和 IP 段。 |
| `rules/personal.conf` | 每条使用自身策略 | 从当前 `default.conf` 保留下来的个人规则，例如 Wise、OKX、Telegram、LINE、Instagram、DNS leak 测试站和自定义策略组。复制到 `[Rule]`，不要把它作为一个统一策略的 `RULE-SET`。 |

## 配置顺序

在 `[Rule]` 中按下面顺序引用列表；策略组名需与你自己的配置一致：

```ini
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/ads.list,REJECT
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/gv.list,GVOICE
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/gemini.list,GEMINI
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/youtube.list,PROXY
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/google.list,GOOGLE
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/apple-ai.list,PROXY
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/apple.list,DIRECT
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/claude.list,CLAUDE
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/openai.list,OPENAI
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/bilibili.list,DIRECT
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/instagram.list,INSTAGRAM
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/threads.list,THREADS
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/facebook.list,FACEBOOK
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/x.list,X
RULE-SET,https://raw.githubusercontent.com/nfrhnh/shadowrocket-rules/main/rules/telegram.list,TELEGRAM
```

然后把 `rules/personal.conf` 的内容复制到这些规则之后、`GEOIP,CN,DIRECT` 和 `FINAL,PROXY` 之前。Apple-AI 必须先于 Apple 的 DIRECT 列表。广告规则排在服务规则前；`exclude/ads.list` 会防止 Apple Intelligence / Private Relay 域名被广告集拦截。

## 更新

在本地克隆仓库后运行：

```sh
python3 build.py
```

构建会拉取上游最新版、合并 `custom/`、应用 `exclude/`、去重和删除已被父级后缀覆盖的域名，再按下方配置顺序，从每个列表中删掉已被排在它前面的列表匹配的条目（例如被 `ads.list` 拦截的 Google 广告域名、已在 `gemini.list` 里的 Google AI 域名），这些条目永远不会命中；因此请按 README 的顺序引用，然后重写 `rules/`。检查 `git diff -- rules` 后再提交。离线复建可用 `python3 build.py --offline`，前提是 `.cache/` 已有源文件。

`custom/<name>.list` 是某个类别的额外匹配项；`custom/personal.conf` 保存有各自策略组的个人路由；`exclude/<name>.list` 按域名值从对应集合中排除规则。

## 来源状态

v2fly 和 VPSDance 会持续维护。Blackmatrix7 仓库已归档，因此 `vendor/blackmatrix7-*.list` 是冻结快照，构建时不会自动变化。原 `Apple_Domain` 列表已并入 `apple.list`：大部分条目已被 Apple 后缀覆盖，其余多为历史促销和仿品站点，只保留了真实 Apple 端点（见 `custom/apple.list`）。RocM301 的 Apple-AI 清单没有发现仓库许可证声明；在公开再分发前应确认其授权。

来源与许可证见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
