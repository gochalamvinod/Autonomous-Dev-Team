import asyncio
import json
import sys

from codeshield.cs import CodeShield


async def main() -> None:
    code = sys.stdin.read()
    if not code.strip():
        print(json.dumps({"is_insecure": False, "issues": []}))
        return

    result = await CodeShield.scan_code(code)
    issues = [
        {
            "pattern_id": getattr(i, "pattern_id", ""),
            "description": getattr(i, "description", ""),
            "severity": str(getattr(i, "severity", "")),
            "line": getattr(i, "line", None),
        }
        for i in (result.issues_found or [])
    ]
    print(json.dumps({"is_insecure": bool(result.is_insecure), "issues": issues}))


if __name__ == "__main__":
    asyncio.run(main())
