# 统一API响应/错误的Pydantic Schema
from __future__ import annotations
# Any 表示“任何类型”，使用它相当于告诉类型检查器：“不要检查这里的类型”。
# Generic 用于创建泛型类，可以处理多种类型而不失去类型安全性。
# TypeVar 用于创建一个类型变量，可以在泛型类或函数中表示一个不确定的类型。使用 TypeVar 可以保持类型关联性和安全性。
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict
# ConfigDict用于配置model行为，比如extra是否允许额外字段

# 定义一个类型变量T（表示代表任何类型），用于泛型（通用变量类型）
T = TypeVar("T")

class Meta(BaseModel):  # Meta是一个可扩展的meta容器
    model_config = ConfigDict(extra="allow")
    # extra="allow"表示输入里出现未声明字段时不报错，并保留这些字段
    # 我们这里希望meta能带任意额外字段，所以设置extra="allow"


class ApiResponse(BaseModel, Generic[T]):  # Generic[T]表示它是一个泛型模型，data的类型由T决定
    data : T
    meta: Meta | None = None  # meta可选，这里用于分页、调试、附加信息等


class Empty(BaseModel):  	# Empty常用于返回只表示成功但是没有数据的场景
    ok: bool = True


class ActionResult(BaseModel):  # 和Empty差不多意思，但是这个更倾向于某个动作的结果
    ok: bool = True  		# 比如这里默认True表示动作执行成功


class ErrorInfo(BaseModel):  # 统一错误结构
    code: str		# 错误码
    message: Any	# 错误信息
    request_id: str	# 谁请求的
    meta: dict[str, Any] | None = None  # 额外信息

class ErrorResponse(BaseModel):  # 对上面的类包一层，争取返回{"error":{"xx":"xx"}}
    error: ErrorInfo
