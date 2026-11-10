from rest_framework import status, generics, serializers
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from .tokens import issue_refresh
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
from django.db import models
from django.conf import settings
from .models import Organization
from .plans import PLAN_ORDER, package_catalog
from .serializers import (
    UserSerializer,
    RegisterSerializer,
    LoginSerializer,
    ForgotPasswordSerializer,
    ResetPasswordSerializer,
    ChangePasswordSerializer,
)

User = get_user_model()


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        org = Organization.objects.create(name="", plan="basic", requested_plan="basic", status="pending")
        user.organization = org
        user.role = "admin"
        user.save(update_fields=["organization", "role"])

        refresh = issue_refresh(user)
        response = Response(
            {
                "access": str(refresh.access_token),
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )
        response.set_cookie(
            key="refresh_token",
            value=str(refresh),
            httponly=True,
            secure=True,  # Set to False if not using HTTPS in dev
            samesite="Lax",
            max_age=7 * 24 * 60 * 60,  # 7 days
        )
        return response


class LoginView(generics.GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = LoginSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"].strip().lower()
        password = serializer.validated_data["password"]

        # Look up user by email or username
        try:
            user_obj = (
                User.objects.select_related("organization")
                .filter(models.Q(email__iexact=email) | models.Q(username__iexact=email))
                .first()
            )
            if user_obj and user_obj.is_active and user_obj.check_password(password):
                user = user_obj
            else:
                user = None
        except Exception:
            user = None

        if not user:
            return Response(
                {"error": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED
            )

        refresh = issue_refresh(user)
        response = Response(
            {
                "access": str(refresh.access_token),
                "user": UserSerializer(user).data,
            }
        )
        response.set_cookie(
            key="refresh_token",
            value=str(refresh),
            httponly=True,
            secure=True,
            samesite="Lax",
            max_age=7 * 24 * 60 * 60,
        )
        return response


class ForgotPasswordView(generics.GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = ForgotPasswordSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        try:
            user = User.objects.get(email=email)
            token = default_token_generator.make_token(user)
            uid = urlsafe_base64_encode(force_bytes(user.pk))

            # Send real email using configured backend (console for now)
            reset_url = f"{settings.FRONTEND_URL}/reset-password/{uid}/{token}/"
            send_mail(
                "Password Reset for ReachEngine",
                f"Use this link to reset your password: {reset_url}",
                "noreply@reachengine.com",
                [email],
                fail_silently=False,
            )

            return Response(
                {"message": "Password reset link has been sent to your email"}
            )
        except User.DoesNotExist:
            # For security, don't reveal if user exists, but we can't send email.
            return Response(
                {
                    "message": "If an account exists with this email, a reset link will be sent"
                },
                status=status.HTTP_200_OK,
            )


class ResetPasswordView(generics.GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = ResetPasswordSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        uidb64 = serializer.validated_data["uidb64"]
        token = serializer.validated_data["token"]
        new_password = serializer.validated_data["new_password"]

        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            user = None

        if user is not None and default_token_generator.check_token(user, token):
            user.set_password(new_password)
            user.save()
            return Response({"message": "Password has been reset successfully"})
        else:
            return Response(
                {"error": "Invalid or expired token"},
                status=status.HTTP_400_BAD_REQUEST,
            )


class TokenRefreshView(generics.GenericAPIView):
    permission_classes = [AllowAny]

    def post(self, request):
        refresh_token = request.COOKIES.get("refresh_token")
        if not refresh_token:
            return Response(
                {"error": "No refresh token provided"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            refresh = RefreshToken(refresh_token)
            user_id = refresh.get("user_id")
            account = User.objects.filter(pk=user_id, is_active=True).first()
            version = int(getattr(account, "jwt_token_version", 1) or 1) if account else 1
            token_version = refresh.get("tv")
            if not account or (version > 1 and (token_version is None or int(token_version) != version)):
                return Response(
                    {"error": "Invalid or expired refresh token"},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            return Response({"access": str(refresh.access_token)})
        except Exception:
            return Response(
                {"error": "Invalid or expired refresh token"},
                status=status.HTTP_401_UNAUTHORIZED,
            )


class LogoutView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        response = Response({"message": "Successfully logged out"})
        response.delete_cookie("refresh_token")
        return response


class LogoutAllDevicesView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        user.jwt_token_version = (user.jwt_token_version or 1) + 1
        user.save(update_fields=["jwt_token_version"])
        response = Response({
            "message": "Successfully logged out across all devices and sessions."
        })
        response.delete_cookie("refresh_token")
        return response


class ChangePasswordView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ChangePasswordSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        if not user.check_password(serializer.validated_data["old_password"]):
            return Response(
                {"old_password": ["Wrong password."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(serializer.validated_data["new_password"])
        user.save()
        return Response({"message": "Password updated successfully"})


class MeView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get_object(self):
        return User.objects.select_related("organization").get(pk=self.request.user.pk)


class OnboardingView(generics.GenericAPIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = User.objects.select_related("organization").get(pk=request.user.pk)
        if user.role == "super_admin" or user.organization_id is None:
            return Response({"error": "This account does not onboard."}, status=status.HTTP_400_BAD_REQUEST)
        if user.role != "admin":
            return Response({"error": "Only the account admin can complete onboarding."}, status=status.HTTP_403_FORBIDDEN)

        org = user.organization
        data = request.data
        if "name" in data:
            org.name = str(data.get("name") or "").strip()[:255]
        if "website" in data:
            org.website = str(data.get("website") or "").strip()[:255]
        if "phone" in data:
            org.phone = str(data.get("phone") or "").strip()[:50]
        if "address" in data:
            org.address = str(data.get("address") or "").strip()
        if "country" in data:
            org.country = str(data.get("country") or "").strip()[:100]
        if "use_case" in data:
            org.use_case = str(data.get("use_case") or "").strip()
        if "expected_monthly_volume" in data and data.get("expected_monthly_volume") not in (None, ""):
            try:
                org.expected_monthly_volume = max(0, int(data.get("expected_monthly_volume")))
            except (TypeError, ValueError):
                return Response({"error": "Expected monthly volume must be a number."}, status=status.HTTP_400_BAD_REQUEST)
        if "requested_plan" in data:
            plan = str(data.get("requested_plan") or "").strip().lower()
            if plan not in PLAN_ORDER:
                return Response({"error": "Unknown package."}, status=status.HTTP_400_BAD_REQUEST)
            org.requested_plan = plan

        complete = str(data.get("complete", "")).lower() in ("1", "true", "yes")
        if complete:
            missing = []
            if not org.name:
                missing.append("company name")
            if not org.address:
                missing.append("postal address")
            if not org.country:
                missing.append("country")
            if not org.requested_plan:
                missing.append("package")
            if missing:
                return Response(
                    {"error": "Missing " + ", ".join(missing) + "."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            org.onboarding_completed = True
            if org.status == "active" and org.plan == "basic" and org.requested_plan == "basic" and not org.approved_at:
                # A brand new signup stays pending until Super Admin approves.
                org.status = "pending"
            user.company_name = org.name
            user.company_address = org.address
            user.save(update_fields=["company_name", "company_address"])

        org.save()
        user.organization = org
        return Response(UserSerializer(user).data)


class PlanCatalogView(generics.GenericAPIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"packages": package_catalog()})
