"""统一响应模型。

定义API的统一响应格式，包括成功响应、错误响应、分页响应等。
"""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

# ============================================================================
# 类型变量
# ============================================================================

T = TypeVar("T")


# ============================================================================
# 基础响应模型
# ============================================================================

class ResponseModel(BaseModel):
    """基础响应模型。

    所有API响应的基类，包含状态码、消息和数据。
    """

    code: int = Field(default=200, description="状态码")
    message: str = Field(default="success", description="响应消息")
    data: Any = Field(default=None, description="响应数据")


# ============================================================================
# 成功响应
# ============================================================================

class SuccessResponse(ResponseModel):
    """成功响应。

    用于表示操作成功，可以包含返回数据。

    Examples:
        >>> SuccessResponse(data={"user_id": 123})
        SuccessResponse(code=200, message='success', data={'user_id': 123})

        >>> SuccessResponse(message="创建成功", data={"id": 456})
        SuccessResponse(code=200, message='创建成功', data={'id': 456})
    """

    code: int = Field(default=200, description="状态码")
    message: str = Field(default="success", description="响应消息")


class DataResponse(BaseModel, Generic[T]):
    """数据响应。

    用于返回特定类型的数据。

    Type Args:
        T: 数据类型

    Examples:
        >>> class User(BaseModel):
        ...     name: str
        >>> DataResponse[User](data=User(name="Alice"))
        DataResponse(code=200, message='success', data=User(name='Alice'))
    """

    code: int = Field(default=200, description="状态码")
    message: str = Field(default="success", description="响应消息")
    data: T = Field(description="响应数据")


# ============================================================================
# 错误响应
# ============================================================================

class ErrorResponse(ResponseModel):
    """错误响应。

    用于表示操作失败。

    Examples:
        >>> ErrorResponse(code=400, message="参数错误")
        ErrorResponse(code=400, message='参数错误', data=None)

        >>> ErrorResponse(
        ...     code=404,
        ...     message="资源不存在",
        ...     details={"resource": "user", "id": 999}
        ... )
        ErrorResponse(code=404, message='资源不存在', data={'details': {...}})
    """

    code: int = Field(description="错误码", ge=400, le=599)
    message: str = Field(description="错误消息")
    error_code: str | None = Field(default=None, description="业务错误码")
    details: dict[str, Any] | None = Field(default=None, description="错误详情")


class ValidationErrorResponse(ErrorResponse):
    """验证错误响应。

    用于表示数据验证失败。

    Examples:
        >>> ValidationErrorResponse(
        ...     message="数据验证失败",
        ...     details={"field": "email", "error": "格式错误"}
        ... )
    """

    code: int = Field(default=422, description="验证错误码")
    error_code: str = Field(default="VALIDATION_ERROR", description="业务错误码")


class NotFoundResponse(ErrorResponse):
    """资源不存在响应。

    Examples:
        >>> NotFoundResponse(message="用户不存在", resource="user", resource_id=123)
    """

    code: int = Field(default=404, description="未找到错误码")
    error_code: str = Field(default="NOT_FOUND", description="业务错误码")
    resource: str | None = Field(default=None, description="资源类型")
    resource_id: str | int | None = Field(default=None, description="资源ID")


class UnauthorizedResponse(ErrorResponse):
    """未授权响应。

    Examples:
        >>> UnauthorizedResponse(message="未登录")
    """

    code: int = Field(default=401, description="未授权错误码")
    error_code: str = Field(default="UNAUTHORIZED", description="业务错误码")


class ForbiddenResponse(ErrorResponse):
    """禁止访问响应。

    Examples:
        >>> ForbiddenResponse(message="权限不足")
    """

    code: int = Field(default=403, description="禁止访问错误码")
    error_code: str = Field(default="FORBIDDEN", description="业务错误码")


class ConflictResponse(ErrorResponse):
    """冲突响应。

    用于表示资源冲突（如重复创建）。

    Examples:
        >>> ConflictResponse(message="邮箱已存在", field="email")
    """

    code: int = Field(default=409, description="冲突错误码")
    error_code: str = Field(default="CONFLICT", description="业务错误码")
    field: str | None = Field(default=None, description="冲突字段")


# ============================================================================
# 分页响应
# ============================================================================

class PaginationMeta(BaseModel):
    """分页元数据。

    Examples:
        >>> PaginationMeta(page=1, page_size=10, total=100)
    """

    page: int = Field(description="当前页码", ge=1)
    page_size: int = Field(description="每页数量", ge=1, le=100)
    total: int = Field(description="总记录数", ge=0)
    total_pages: int = Field(description="总页数", ge=0)

    has_next: bool = Field(description="是否有下一页")
    has_prev: bool = Field(description="是否有上一页")


class PaginatedResponse(BaseModel, Generic[T]):
    """分页响应。

    用于返回分页数据。

    Type Args:
        T: 数据项类型

    Examples:
        >>> class User(BaseModel):
        ...     name: str
        >>> items = [User(name="Alice"), User(name="Bob")]
        >>> meta = PaginationMeta(
        ...     page=1,
        ...     page_size=10,
        ...     total=2,
        ...     total_pages=1,
        ...     has_next=False,
        ...     has_prev=False
        ... )
        >>> PaginatedResponse[User](items=items, meta=meta)
    """

    code: int = Field(default=200, description="状态码")
    message: str = Field(default="success", description="响应消息")
    data: list[T] = Field(description="数据列表")
    meta: PaginationMeta = Field(description="分页元数据")


# ============================================================================
# 批量操作响应
# ============================================================================

class BulkOperationResult(BaseModel):
    """批量操作结果。

    Examples:
        >>> BulkOperationResult(total=10, succeeded=8, failed=2)
    """

    total: int = Field(description="总数", ge=0)
    succeeded: int = Field(description="成功数", ge=0)
    failed: int = Field(description="失败数", ge=0)

    success_ids: list[Any] = Field(default_factory=list, description="成功的ID列表")
    error_details: list[dict[str, Any]] = Field(
        default_factory=list,
        description="错误详情列表"
    )


class BulkResponse(BaseModel):
    """批量操作响应。

    Examples:
        >>> BulkResponse(
        ...     message="批量创建完成",
        ...     result=BulkOperationResult(total=10, succeeded=8, failed=2)
        ... )
    """

    code: int = Field(default=200, description="状态码")
    message: str = Field(description="响应消息")
    result: BulkOperationResult = Field(description="批量操作结果")


# ============================================================================
# 健康检查响应
# ============================================================================

class HealthCheckResponse(BaseModel):
    """健康检查响应。

    Examples:
        >>> HealthCheckResponse(status="healthy", version="1.0.0")
    """

    status: str = Field(description="服务状态（healthy/unhealthy/degraded）")
    version: str = Field(description="版本号")
    timestamp: str | None = Field(default=None, description="检查时间")

    dependencies: dict[str, str] | None = Field(
        default=None,
        description="依赖服务状态"
    )


# ============================================================================
# 响应工厂函数
# ============================================================================

def success(data: Any = None, message: str = "success") -> SuccessResponse:
    """创建成功响应。

    Args:
        data: 响应数据
        message: 响应消息

    Returns:
        SuccessResponse

    Examples:
        >>> success(data={"id": 123}, message="创建成功")
        SuccessResponse(code=200, message='创建成功', data={'id': 123})
    """
    return SuccessResponse(code=200, message=message, data=data)


def error(
    code: int = 500,
    message: str = "Internal server error",
    error_code: str | None = None,
    details: dict[str, Any] | None = None,
) -> ErrorResponse:
    """创建错误响应。

    Args:
        code: 错误码
        message: 错误消息
        error_code: 业务错误码
        details: 错误详情

    Returns:
        ErrorResponse

    Examples:
        >>> error(code=400, message="参数错误")
        ErrorResponse(code=400, message='参数错误')
    """
    return ErrorResponse(
        code=code,
        message=message,
        error_code=error_code,
        details=details
    )


def not_found(
    message: str = "Resource not found",
    resource: str | None = None,
    resource_id: str | int | None = None,
) -> NotFoundResponse:
    """创建未找到响应。

    Args:
        message: 错误消息
        resource: 资源类型
        resource_id: 资源ID

    Returns:
        NotFoundResponse

    Examples:
        >>> not_found(message="用户不存在", resource="user", resource_id=123)
        NotFoundResponse(code=404, message='用户不存在')
    """
    return NotFoundResponse(
        code=404,
        message=message,
        resource=resource,
        resource_id=resource_id
    )


def validation_error(
    message: str = "Validation failed",
    details: dict[str, Any] | None = None,
) -> ValidationErrorResponse:
    """创建验证错误响应。

    Args:
        message: 错误消息
        details: 错误详情

    Returns:
        ValidationErrorResponse

    Examples:
        >>> validation_error(
        ...     message="数据验证失败",
        ...     details={"field": "email", "error": "格式错误"}
        ... )
    """
    return ValidationErrorResponse(message=message, details=details)


def unauthorized(message: str = "Unauthorized") -> UnauthorizedResponse:
    """创建未授权响应。

    Args:
        message: 错误消息

    Returns:
        UnauthorizedResponse

    Examples:
        >>> unauthorized(message="请先登录")
        UnauthorizedResponse(code=401, message='请先登录')
    """
    return UnauthorizedResponse(code=401, message=message)


def forbidden(message: str = "Forbidden") -> ForbiddenResponse:
    """创建禁止访问响应。

    Args:
        message: 错误消息

    Returns:
        ForbiddenResponse

    Examples:
        >>> forbidden(message="权限不足")
        ForbiddenResponse(code=403, message='权限不足')
    """
    return ForbiddenResponse(code=403, message=message)


def conflict(
    message: str = "Resource conflict",
    field: str | None = None,
) -> ConflictResponse:
    """创建冲突响应。

    Args:
        message: 错误消息
        field: 冲突字段

    Returns:
        ConflictResponse

    Examples:
        >>> conflict(message="邮箱已存在", field="email")
        ConflictResponse(code=409, message='邮箱已存在')
    """
    return ConflictResponse(code=409, message=message, field=field)


def paginated(
    items: list[T],
    page: int,
    page_size: int,
    total: int,
) -> PaginatedResponse[T]:
    """创建分页响应。

    Args:
        items: 数据列表
        page: 当前页码
        page_size: 每页数量
        total: 总记录数

    Returns:
        PaginatedResponse

    Examples:
        >>> items = [{"id": 1}, {"id": 2}]
        >>> paginated(items, page=1, page_size=10, total=2)
        PaginatedResponse(...)
    """
    total_pages = (total + page_size - 1) // page_size if page_size > 0 else 0

    meta = PaginationMeta(
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1,
    )

    return PaginatedResponse(
        code=200,
        message="success",
        data=items,
        meta=meta,
    )


def bulk_operation(
    total: int,
    succeeded: int,
    failed: int,
    message: str = "Bulk operation completed",
) -> BulkResponse:
    """创建批量操作响应。

    Args:
        total: 总数
        succeeded: 成功数
        failed: 失败数
        message: 响应消息

    Returns:
        BulkResponse

    Examples:
        >>> bulk_operation(total=10, succeeded=8, failed=2)
        BulkResponse(...)
    """
    result = BulkOperationResult(
        total=total,
        succeeded=succeeded,
        failed=failed,
    )

    return BulkResponse(
        code=200,
        message=message,
        result=result,
    )


def health_check(
    status: str = "healthy",
    version: str = "1.0.0",
    dependencies: dict[str, str] | None = None,
) -> HealthCheckResponse:
    """创建健康检查响应。

    Args:
        status: 服务状态
        version: 版本号
        dependencies: 依赖服务状态

    Returns:
        HealthCheckResponse

    Examples:
        >>> health_check(
        ...     status="healthy",
        ...     version="1.0.0",
        ...     dependencies={"database": "ok", "redis": "ok"}
        ... )
    """
    from datetime import datetime

    return HealthCheckResponse(
        status=status,
        version=version,
        timestamp=datetime.utcnow().isoformat(),
        dependencies=dependencies,
    )
