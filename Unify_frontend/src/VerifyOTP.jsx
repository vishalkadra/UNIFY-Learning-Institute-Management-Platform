import { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { MailCheck } from "lucide-react";
import API, { getApiError } from "./api";

function VerifyOTP() {
  const navigate = useNavigate();
  const location = useLocation();

  const [otp, setOtp] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const email = location.state?.email || "";
  const isPasswordReset = location.state?.purpose === "password_reset";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    if (!email) {
      setError("Email not found. Please start the process again.");
      return;
    }

    if (isPasswordReset && newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);

    try {
      if (isPasswordReset) {
        await API.post("/otp/reset-password/", {
          email,
          code: otp,
          new_password: newPassword,
        });

        navigate("/login", {
          state: {
            message: "Password reset successfully. Please log in with your new password.",
          },
        });
      } else {
        await API.post("/otp/verify/", {
          email,
          code: otp,
        });

        navigate("/login", {
          state: {
            message: "Email verified. You can now log in.",
          },
        });
      }
    } catch (err) {
      console.error(err);
      setError(
        getApiError(
          err,
          isPasswordReset
            ? "Failed to reset password. Please try again."
            : "Invalid OTP. Please try again."
        )
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-shell">
      <form
        onSubmit={handleSubmit}
        className="form-card"
        style={{ maxWidth: "440px", width: "100%" }}
      >
        <div className="text-center mb-4">
          <span className="icon-badge icon-badge--lg auth-card-icon" aria-hidden="true">
            <MailCheck size={30} />
          </span>

          <h3 className="mb-1">
            {isPasswordReset ? "Reset Password" : "Verify OTP"}
          </h3>

          <p className="text-muted small mb-0">{email}</p>
        </div>

        {error && (
          <div className="alert alert-danger py-2" role="alert">
            {error}
          </div>
        )}

        <div className="mb-4">
          <label htmlFor="otp" className="form-label">
            OTP
          </label>

          <input
            id="otp"
            type="text"
            name="otp"
            value={otp}
            onChange={(e) => setOtp(e.target.value)}
            className="form-control form-control-lg text-center"
            style={{ letterSpacing: "0.4em", fontWeight: 700 }}
            autoComplete="one-time-code"
            placeholder="Enter OTP"
            maxLength={6}
            inputMode="numeric"
            pattern="[0-9]{6}"
            required
          />
        </div>

        {isPasswordReset && (
          <>
            <div className="mb-3">
              <label htmlFor="newPassword" className="form-label">
                New Password
              </label>

              <input
                id="newPassword"
                type="password"
                className="form-control"
                placeholder="Enter new password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                autoComplete="new-password"
                required
              />
            </div>

            <div className="mb-4">
              <label htmlFor="confirmPassword" className="form-label">
                Confirm New Password
              </label>

              <input
                id="confirmPassword"
                type="password"
                className="form-control"
                placeholder="Confirm new password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                autoComplete="new-password"
                required
              />
            </div>
          </>
        )}

        <button
          type="submit"
          className="btn btn-primary btn-lg w-100"
          disabled={loading}
        >
          {loading
            ? "Please wait..."
            : isPasswordReset
              ? "Reset Password"
              : "Verify OTP"}
        </button>
      </form>
    </div>
  );
}

export default VerifyOTP;