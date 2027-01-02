import time
import uuid

from cryptography.fernet import InvalidToken
from tortoise import fields, models

from core.config import CIPHER_SUITE


class EncryptionOperationError(ValueError):
    """Errors that occur during encryption/decryption of database data."""


class EncryptedTextField(fields.TextField):
    """
    Tortoise ORM custom field for transparent encryption of text data.
    Values are encrypted when writing to the database and decrypted when reading.
    """

    def to_db_value(self, value, instance):
        if value is None:
            return None
        try:
            return CIPHER_SUITE.encrypt(str(value).encode("utf-8")).decode("utf-8")
        except Exception as exc:
            raise EncryptionOperationError("Failed to encrypt ORM field value") from exc

    def to_python_value(self, value):
        if value is None:
            return None
        try:
            return CIPHER_SUITE.decrypt(str(value).encode("utf-8")).decode("utf-8")
        except InvalidToken:
            return str(value)
        except Exception as exc:
            raise EncryptionOperationError("Failed to decrypt ORM field value") from exc


class Node(models.Model):
    """
    Node (server) model connected to the master bot.
    Contains configuration info, resource consumption stats, and billing details.
    """
    id = fields.IntField(pk=True)
    token_hash = fields.CharField(max_length=64, unique=True, index=True)
    token_safe = EncryptedTextField()
    name = EncryptedTextField()
    ip = EncryptedTextField()
    created_at = fields.FloatField(default=time.time)
    last_seen = fields.FloatField(default=0)
    stats = fields.JSONField(default=dict)
    history = fields.JSONField(default=list)
    tasks = fields.JSONField(default=list)
    extra_state = fields.JSONField(default=dict)
    is_cloud = fields.BooleanField(default=False)
    provider_name = fields.CharField(max_length=100, null=True)
    next_payment_date = fields.DatetimeField(null=True)
    billing_amount = fields.FloatField(null=True)
    billing_period_months = fields.IntField(default=1)
    currency = fields.CharField(max_length=10, default="$")
    reminder_enabled = fields.BooleanField(default=False)

    class Meta:
        table = "nodes"


class NodeOperation(models.Model):
    id = fields.IntField(pk=True)
    delivery_id = fields.UUIDField(default=uuid.uuid4, unique=True)
    node_id = fields.IntField(index=True)
    command = fields.CharField(max_length=128)
    requested_by = fields.BigIntField()
    payload = EncryptedTextField()
    result = EncryptedTextField(null=True)
    status = fields.CharField(max_length=16, default="queued", index=True)
    created_at = fields.FloatField()
    updated_at = fields.FloatField(default=time.time)

    class Meta:
        table = "node_operations"


class NodeClientUpdate(models.Model):
    id = fields.IntField(pk=True)
    node = fields.ForeignKeyField("models.Node", on_delete=fields.CASCADE)
    rollout = fields.CharField(max_length=32, index=True)
    requested_by = fields.BigIntField(index=True)
    branch = fields.CharField(max_length=255)
    commit = fields.CharField(max_length=40)
    status = fields.CharField(max_length=16, default="pending")
    expires_at = fields.FloatField()


class MetricSample(models.Model):
    """
    Resource history sample for an agent or node.
    res = 0 — raw sample, 60/300 — averaged 1-minute/5-minute buckets.
    rx/tx are stored as speed in bytes per second.
    """
    id = fields.BigIntField(pk=True)
    source = fields.CharField(max_length=32)
    res = fields.SmallIntField(default=0)
    t = fields.IntField()
    cpu = fields.FloatField(default=0)
    ram = fields.FloatField(default=0)
    swap = fields.FloatField(null=True)
    disk = fields.FloatField(default=0)
    rx = fields.FloatField(default=0)
    tx = fields.FloatField(default=0)

    class Meta:
        table = "metric_samples"
        indexes = (("source", "res", "t"),)


class NetworkSample(models.Model):
    """Measured interface rates and per-interval RX and TX peaks, in bytes per second."""

    id = fields.BigIntField(pk=True)
    source = fields.CharField(max_length=32)
    interface = fields.CharField(max_length=128)  # Empty string denotes total traffic.
    res = fields.SmallIntField()
    t = fields.IntField()
    rx = fields.FloatField()
    tx = fields.FloatField()

    class Meta:
        table = "network_samples"
        indexes = (("source", "res", "t", "interface"), ("res", "t"))


class PingSample(models.Model):
    """Host latency in milliseconds, using the network history's retention tiers."""

    id = fields.BigIntField(pk=True)
    source = fields.CharField(max_length=32)
    res = fields.SmallIntField(default=0)
    t = fields.IntField()
    ping = fields.FloatField(null=True)

    class Meta:
        table = "ping_samples"
        indexes = (("source", "res", "t"), ("res", "t"))


class WebPushSubscription(models.Model):
    """
    Browser or PWA subscription for Web Push notifications.
    Stores push endpoint and cryptographic keys (p256dh, auth).
    """
    id = fields.IntField(pk=True)
    user_id = fields.BigIntField(index=True)
    endpoint = fields.TextField()
    p256dh = fields.TextField()
    auth = fields.TextField()
    user_agent = fields.CharField(max_length=255, null=True)
    created_at = fields.FloatField(default=time.time)

    class Meta:
        table = "web_push_subscriptions"
