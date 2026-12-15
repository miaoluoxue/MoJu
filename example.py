"""Python 3.9+: py -3 example.py 仅检测；probe 与 run 需要显式取消注释。"""
import moju

if __name__ == '__main__':
    print(moju.doctor())
    # probe 会消耗模型额度。旧版本可改用 plain=True。
    # print(moju.probe(plain=False))
    # run 允许 Codex 在指定项目写入，请使用干净 Git 工作区。
    # JOB 是项目外独立目录，放置 UTF-8 的 job.json 和 brief.txt。
    # job.json: {"goal":"修复导出","scope":"仅导出模块和测试","items":{"A1":"中文 CSV 回读一致"},"limit":3}
    # brief.txt: 先复现中文字段问题，再修复并运行回归测试。
    # result = moju.run(r'D:\project',r'D:\jobs\csv',['A1'],timeout=600)
    # print(result.code, result.directory, result.report)
    # 0 仅自报通过，6 需人工核对文本，5 证据缺失，4 超时，其他非零为错误。
    # 不自动重试：失败时也可能已写文件。日志可能含私有内容。
