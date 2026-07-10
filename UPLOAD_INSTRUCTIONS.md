# GitHub 库存自动抓取配置

请将本目录中的所有内容上传到 `rayeharis-code/walmart-report` 仓库根目录，并保留目录结构。

上传后，在仓库中配置以下四个 Actions Secrets：

- `WM9_CLIENT_ID`
- `WM9_CLIENT_SECRET`
- `WM12_CLIENT_ID`
- `WM12_CLIENT_SECRET`

配置路径：

`Settings -> Secrets and variables -> Actions -> New repository secret`

然后确认 GitHub Actions 可以写入仓库：

`Settings -> Actions -> General -> Workflow permissions -> Read and write permissions`

工作流位于 `.github/workflows/daily-inventory.yml`，默认每天北京时间 08:00 运行，也可以在 Actions 页面手动运行一次测试。

库存快照将保存到：

- `data/inventory_history/WM9/YYYY-MM-DD.json`
- `data/inventory_history/WM12/YYYY-MM-DD.json`

不要上传本地的 `.env`、`.env.WM9`、`.env.WM12`、`data/raw/` 或订单原始数据。
