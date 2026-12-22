# GPT Pareto Explorer

[在线查看 / Live demo](https://scottwyc.github.io/gpt-pareto-explorer/)

直接打开 `index.html`（与 `data.js` 同目录）即可离线使用，无需安装依赖。拖动旋转，滚轮缩放，点击模型图例突出各档位。正视、右视保留三目标前沿；二维页签只比较对应的两项指标。

- X 成本（美元/任务，默认线性），Y 输出速度（tokens/s），Z 智能指数。成本越低越好，速度与智能越高越好。
- 颜色表示模型，形状表示思考档位。实心为前沿，空心为被支配点，默认淡化。若另一档位每项都不差且至少一项更好，该点就被支配。
- 可切换三维插值示意面、二维前沿线和点标签。导出 PNG 时可分别选择模型和档位图例。
- 导出预览默认勾选「右侧 Pareto 天梯图」。天梯按所选前沿定义和系列筛选列出完整前沿，按智能指数降序排列，不压缩主图。
- PNG 默认按 100% 居中导出全图。放大后，选择「当前倍率 · 扩展全图居中」可保留标签与点距的比例，并补全屏幕外的部分；选择「当前视野」则只导出当前可见区域。
- 数据每日自动抓取自 [Artificial Analysis](https://artificialanalysis.ai/models)（GitHub Actions，抓取日期显示在页眉与页脚）。输出速度每日更新；部分型号的「智能指数 / 每任务成本」已被 AA 下架，这两项保留最后可得值（2026-12-12 快照），页脚以小字注明具体型号与日期。Persistent 缺少速度，开启后，三维星标仅表示成本与智能的投影，虚线表示速度未知，不参与三目标判定。智能–成本二维图按两项实测值比较。

The visualization code is licensed under MIT. Third-party benchmark data and trademarks are not covered by this license. This is an independent visualization, not an official benchmark release.
