import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ProjectContractTests(unittest.TestCase):
    def test_prd_requires_test_before_completion(self):
        prd = (ROOT / "PRD.md").read_text(encoding="utf-8")
        self.assertIn("#### Rule 7：任务必须通过测试才能完成", prd)
        self.assertIn("### 11.3 任务验收强制规则", prd)
        self.assertIn("不得标记为完成", prd)

    def test_readme_exposes_the_same_acceptance_gate(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("## 开发验收门槛", readme)
        self.assertIn("不得标记任务完成", readme)


if __name__ == "__main__":
    unittest.main()
