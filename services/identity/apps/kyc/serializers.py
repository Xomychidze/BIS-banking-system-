from datetime import date

from rest_framework import serializers

from .models import KycApplication


class SubmitSerializer(serializers.Serializer):
    full_name = serializers.CharField(min_length=2, max_length=200)
    iin = serializers.RegexField(r"^[0-9]{12}$", error_messages={"invalid": "ИИН состоит из 12 цифр"})
    birth_date = serializers.DateField()
    document_number = serializers.RegexField(r"^[A-Za-z0-9]{5,20}$", error_messages={"invalid": "5-20 букв и цифр"})

    def validate_full_name(self, v):
        return " ".join(v.split())

    def validate_birth_date(self, v):
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 18 or age > 120:
            raise serializers.ValidationError("Клиенту должно быть не меньше 18 лет")
        return v

    def validate_document_number(self, v):
        return v.upper()


class DecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approved", "rejected"])
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        attrs["reason"] = attrs["reason"].strip()
        if attrs["decision"] == "rejected" and len(attrs["reason"]) < 3:
            raise serializers.ValidationError({"reason": "Укажите причину отказа"})
        return attrs


def application_out(a: KycApplication) -> dict:
    return {
        "id": str(a.id),
        "user_id": str(a.user_id),
        "email": a.user.email,
        "full_name": a.full_name,
        "iin": a.iin,
        "birth_date": a.birth_date.isoformat(),
        "document_number": a.document_number,
        "status": a.status,
        "reason": a.reason,
        "submitted_at": a.submitted_at.isoformat(),
        "decided_at": a.decided_at.isoformat() if a.decided_at else None,
    }
