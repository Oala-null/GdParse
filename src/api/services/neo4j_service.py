#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Neo4j 知识图谱同步服务
将图谱数据推送到 Neo4j（幂等操作：先清除旧子图，再全量写入）

Neo4j 图谱模式:
  (:Disease) -[:HAS_PHASE]→ (:Phase) -[:HAS_TREATMENT]→ (:Treatment)
    -[:EXPANDS_TO]→ (:InsuranceItem) -[:IN_CATALOG]→ (:CatalogEntry)
"""

import os
import logging
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

# Neo4j 连接配置
NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://192.168.31.62:7687")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "")  # 从环境变量/.env 读取，禁止硬编码明文密码
NEO4J_DATABASE = os.environ.get("NEO4J_DATABASE", "neo4j")

_driver = None


def get_driver():
    """获取 Neo4j 驱动（懒初始化）"""
    global _driver
    if _driver is None:
        try:
            from neo4j import GraphDatabase
            _driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
            _driver.verify_connectivity()
            logger.info(f"Neo4j 连接成功: {NEO4J_URI}")
        except Exception as e:
            logger.warning(f"Neo4j 连接失败: {e}")
            _driver = None
            raise
    return _driver


def close_driver():
    """关闭 Neo4j 驱动"""
    global _driver
    if _driver:
        _driver.close()
        _driver = None


def clear_disease_subgraph(tx, disease_name: str):
    """清除指定疾病的旧子图（幂等操作的前半部分）"""
    tx.run("""
        MATCH (d:Disease {name: $name})
        OPTIONAL MATCH (d)-[*]->(n)
        DETACH DELETE d, n
    """, name=disease_name)


def write_graph_to_neo4j(graph_data: Dict, disease_name: str) -> Tuple[int, int]:
    """
    将图谱数据写入 Neo4j

    :param graph_data: 流水线输出的完整 JSON
    :param disease_name: 疾病名称
    :return: (节点数, 边数)
    """
    driver = get_driver()
    node_count = 0
    edge_count = 0

    with driver.session(database=NEO4J_DATABASE) as session:
        # 第1步: 清除旧子图
        session.execute_write(clear_disease_subgraph, disease_name)

        # 第2步: 创建 Disease 节点
        session.run(
            "CREATE (:Disease {name: $name})",
            name=disease_name
        )
        node_count += 1

        # 第3步: 兼容转换后遍历治疗章节
        from api.services.compat_service import normalize_graph_data
        graph_data = normalize_graph_data(graph_data)

        for order, chapter in enumerate(graph_data.get("治疗章节", []), start=1):
            chapter_name = chapter.get("章节名称", "")
            treatments = chapter.get("治疗措施", [])
            if not treatments:
                continue
            n, e = _write_phase(session, disease_name, chapter_name, order, treatments)
            node_count += n
            edge_count += e

    return node_count, edge_count


def _write_phase(session, disease_name: str, phase_name: str, order: int, treatments: list) -> Tuple[int, int]:
    """写入一个治疗阶段及其下属治疗项和展开项"""
    node_count = 0
    edge_count = 0

    # 创建 Phase 节点 + 连接 Disease
    session.run("""
        MATCH (d:Disease {name: $disease})
        CREATE (p:Phase {name: $phase})
        CREATE (d)-[:HAS_PHASE {order: $order}]->(p)
    """, disease=disease_name, phase=phase_name, order=order)
    node_count += 1
    edge_count += 1

    for item in treatments:
        treat_name = item.get("治疗名称", "")
        if not treat_name:
            continue

        # 创建 Treatment 节点
        session.run("""
            MATCH (d:Disease {name: $disease})-[:HAS_PHASE]->(p:Phase {name: $phase})
            CREATE (t:Treatment {
                name: $name,
                type: $type,
                level: $level,
                purpose: $purpose,
                evidence: $evidence
            })
            CREATE (p)-[:HAS_TREATMENT]->(t)
        """,
            disease=disease_name, phase=phase_name,
            name=treat_name,
            type=item.get("治疗类型", ""),
            level=item.get("实施级别", ""),
            purpose=item.get("治疗目的", ""),
            evidence=item.get("指南依据", ""),
        )
        node_count += 1
        edge_count += 1

        # 展开项（兼容 v2：无展开项时从治疗项自身提取编码）
        expand_items = item.get("展开项目", [])
        if not expand_items:
            # v2 格式兼容: 直接从治疗项创建 InsuranceItem
            code = item.get("医保核心编码", "")
            if code:
                session.run("""
                    MATCH (d:Disease {name: $disease})-[:HAS_PHASE]->(p:Phase {name: $phase})-[:HAS_TREATMENT]->(t:Treatment {name: $treat})
                    CREATE (i:InsuranceItem {
                        code: $code,
                        name: $name,
                        category: $category,
                        confidence: $confidence,
                        necessity: $necessity,
                        matched: true
                    })
                    CREATE (t)-[:MAPS_TO]->(i)
                """,
                    disease=disease_name, phase=phase_name, treat=treat_name,
                    code=code,
                    name=item.get("医保核心名称", treat_name),
                    category=item.get("治疗类型", ""),
                    confidence=item.get("匹配评分", 0) or (item.get("语义相似度", 0) * 100),
                    necessity=item.get("实施级别", ""),
                )
                node_count += 1
                edge_count += 1

        for exp in expand_items:
            exp_name = exp.get("展开名称", "")
            code = exp.get("医保核心编码", "")
            if not exp_name:
                continue

            session.run("""
                MATCH (d:Disease {name: $disease})-[:HAS_PHASE]->(p:Phase {name: $phase})-[:HAS_TREATMENT]->(t:Treatment {name: $treat})
                CREATE (i:InsuranceItem {
                    code: $code,
                    name: $exp_name,
                    category: $category,
                    confidence: $confidence,
                    necessity: $necessity,
                    matched: $matched
                })
                CREATE (t)-[:EXPANDS_TO]->(i)
            """,
                disease=disease_name, phase=phase_name, treat=treat_name,
                code=code,
                exp_name=exp_name,
                category=exp.get("项目类别", ""),
                confidence=exp.get("匹配置信度", 0),
                necessity=exp.get("必要性", ""),
                matched=exp.get("matched", True),
            )
            node_count += 1
            edge_count += 1

            # CatalogEntry（如果有编码溯源）
            trace = exp.get("编码溯源")
            if trace and code:
                source = trace.get("目录来源", "")
                core_name = exp.get("医保核心名称", exp_name)
                session.run("""
                    MATCH (i:InsuranceItem {code: $code, name: $exp_name})
                    MERGE (c:CatalogEntry {code: $code, name: $core_name, source: $source})
                    MERGE (i)-[:IN_CATALOG]->(c)
                """,
                    code=code, exp_name=exp_name,
                    core_name=core_name, source=source,
                )
                node_count += 1
                edge_count += 1

    return node_count, edge_count
