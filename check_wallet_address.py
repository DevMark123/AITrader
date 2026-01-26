"""检查私钥对应的钱包地址"""
from eth_account import Account

# 测试脚本中使用的私钥
TEST_PRIVATE_KEY = "REDACTED"

# 从私钥生成地址
account = Account.from_key(TEST_PRIVATE_KEY)
derived_address = account.address

print("=" * 60)
print("私钥地址验证")
print("=" * 60)
print(f"私钥: {TEST_PRIVATE_KEY}")
print(f"派生地址: {derived_address}")
print()
print("测试脚本连接到的钱包地址应该与上述派生地址一致")
print("=" * 60)
