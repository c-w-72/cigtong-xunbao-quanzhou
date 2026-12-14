"""数据访问层：每张业务表一个模块，SQL 只写在这里。

新增查询时：在本目录建模块 → 在 api 里调用，不要在 api 层直接拼 SQL。
依赖方向：api → repositories → db；repositories 不导入 api。
"""
