import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import unicodedata
import smtplib

from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


# ==================================================
# CONFIG
# ==================================================

st.set_page_config(
    page_title="Time Control Platform",
    page_icon="⏱️",
    layout="wide",
)

MINIMUM_DAILY_HOURS = 8


# ==================================================
# TRANSLATIONS (display only, internal values unchanged)
# ==================================================

STATUS_DISPLAY_MAP = {
    "✅ Cumple": "✅ Compliant",
    "❌ No registró tiempo": "❌ No time logged",
    "❌ Horas insuficientes": "❌ Insufficient hours",
    "🟣 Prestación de servicio": "🟣 Independent Contractor Agreement",
    "✅ Match": "✅ Match",
    "🚨 Review": "🚨 Review",
}


def translate_status(value):
    if pd.isna(value):
        return value
    s = str(value)
    if s in STATUS_DISPLAY_MAP:
        return STATUS_DISPLAY_MAP[s]
    return s


def translate_status_series(series):
    return series.astype(str).map(translate_status)


# ==================================================
# FUNCTIONS
# ==================================================

def send_test_email(recipient, subject, body, cc_recipients=None):
    try:
        smtp_server = st.secrets["SMTP_SERVER"]
        smtp_port = int(st.secrets["SMTP_PORT"])

        smtp_user = st.secrets["SMTP_USER"]
        smtp_password = st.secrets["SMTP_PASSWORD"]

        msg = MIMEMultipart("alternative")
        msg["From"] = smtp_user
        msg["To"] = recipient
        msg["Subject"] = subject

        if cc_recipients:
            msg["Cc"] = "; ".join(cc_recipients)

        text_fallback = (
            "Time Control Platform - Incident Report\n\n"
            "Please open this email in an HTML-capable client to view the full report.\n"
        )

        msg.attach(MIMEText(text_fallback, "plain"))
        msg.attach(MIMEText(body, "html"))

        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        server.login(smtp_user, smtp_password)

        all_recipients = [recipient]

        if cc_recipients:
            all_recipients.extend(cc_recipients)

        server.sendmail(
            smtp_user,
            all_recipients,
            msg.as_string()
        )
        server.quit()

        return True, "Email sent successfully"

    except Exception as e:
        return False, str(e)


def normalize_name(text):
    if pd.isna(text):
        return ""
    text = str(text).strip().upper()
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = " ".join(text.split())
    return text


def build_user_mapping(df_names):
    mappings = []
    source_columns = ["NAME TG", "NAME CL", "NAME SB"]

    for _, row in df_names.iterrows():
        correct_name = row.get("NAME CORRECT")
        if pd.isna(correct_name):
            continue
        for col in source_columns:
            source_name = row.get(col)
            if pd.notna(source_name):
                mappings.append(
                    {
                        "SOURCE_NAME": normalize_name(source_name),
                        "NAME_CORRECT": correct_name,
                    }
                )

    if len(mappings) == 0:
        return {}

    map_df = pd.DataFrame(mappings)
    return dict(zip(map_df["SOURCE_NAME"], map_df["NAME_CORRECT"]))


def convert_duration_to_hours(duration):
    try:
        td = pd.to_timedelta(str(duration))
        return round(td.total_seconds() / 3600, 4)
    except Exception:
        return 0


def get_novelty_status(user, target_date, df_novelties):
    result = df_novelties[
        (df_novelties["Persona"] == user)
        & (df_novelties["Fecha Inicio"] <= target_date)
        & (df_novelties["Fecha Fin"] >= target_date)
    ]
    if len(result) > 0:
        return result.iloc[0]["Tipo de Novedad"]
    return None


def generate_email_html(
    employee_name,
    compliance_df,
    attendance_df,
    start_date,
    end_date,
):
    """
    Genera el HTML corporativo del correo.
    Diseñado para renderizar bien en Outlook, Gmail, Apple Mail, etc.
    Usa estilos INLINE en tablas (Outlook descarta <style> en <head>).
    Sin nth-child, sin overflow:hidden en tablas, sin border-radius en tablas.
    """

    BLUE = "#012338"
    ROW_ALT = "#fafbfd"
    ROW_WHITE = "#ffffff"
    BORDER = "#e2e8f0"

    def _status_bg(status):
        s = str(status).lower()
        if "insuficiente" in s or "no registró" in s or "insufficient" in s or "no time" in s or "review" in s:
            return "#fef3c7", "#92400e"
        return "#d5f5e3", "#1e8449"

    def _status_badge(status):
        display = translate_status(status)
        bg, fg = _status_bg(status)
        return (
            f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" '
            f'style="display:inline-block;background-color:{bg};border-radius:12px;">'
            f'<tr><td style="padding:3px 10px;font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:11px;font-weight:700;color:{fg};white-space:nowrap;">{display}</td></tr>'
            f'</table>'
        )

    compliance_rows_html = ""
    for idx, (_, row) in enumerate(compliance_df.iterrows()):
        row_bg = ROW_WHITE if idx % 2 == 0 else ROW_ALT
        compliance_rows_html += (
            f'<tr>'
            f'<td style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;color:#2a3a4a;">{row["Date"]}</td>'
            f'<td align="right" style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;color:#2a3a4a;">{float(row["Hours Required"]):.2f}</td>'
            f'<td align="right" style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;color:#2a3a4a;">{float(row["Hours Worked"]):.2f}</td>'
            f'<td style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;color:#2a3a4a;">{_status_badge(row["Status"])}</td>'
            f'</tr>'
        )

    compliance_block = ""
    if compliance_rows_html:
        compliance_block = f"""
        <div style="padding:18px 22px 4px 22px;">
            <div style="font-size:13px;font-weight:700;color:{BLUE};
                text-transform:uppercase;letter-spacing:0.6px;margin-bottom:10px;
                font-family:Segoe UI,Arial,sans-serif;"> Compliance Incidents</div>

            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                style="width:100%;border-collapse:collapse;margin-bottom:18px;">
                <tr>
                    <th align="left" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Date</th>
                    <th align="right" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Required</th>
                    <th align="right" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Reported</th>
                    <th align="left" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Status</th>
                </tr>
                {compliance_rows_html}
            </table>
        </div>
        """

    attendance_rows_html = ""
    for idx, (_, row) in enumerate(attendance_df.iterrows()):
        row_bg = ROW_WHITE if idx % 2 == 0 else ROW_ALT
        diff = row.get("Difference_Hours", 0)
        try:
            diff_val = float(diff) if pd.notna(diff) else 0.0
        except Exception:
            diff_val = 0.0
        attendance_rows_html += (
            f'<tr>'
            f'<td style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;color:#2a3a4a;">{row["Date"]}</td>'
            f'<td align="right" style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;color:#2a3a4a;">{float(row["Platform_Hours"]):.2f}</td>'
            f'<td align="right" style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;color:#2a3a4a;">{float(row["Attendance_Hours"]):.2f}</td>'
            f'<td align="right" style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;font-weight:600;color:#c0392b;">{diff_val:.2f}</td>'
            f'<td style="padding:11px 14px;border-bottom:1px solid #eef2f6;'
            f'background-color:{row_bg};font-family:Segoe UI,Arial,sans-serif;'
            f'font-size:13px;color:#2a3a4a;">{_status_badge(row["Status"])}</td>'
            f'</tr>'
        )

    attendance_block = ""
    if attendance_rows_html:
        attendance_block = f"""
        <div style="padding:18px 22px 4px 22px;">
            <div style="font-size:13px;font-weight:700;color:{BLUE};
                text-transform:uppercase;letter-spacing:0.6px;margin-bottom:10px;
                font-family:Segoe UI,Arial,sans-serif;"> Platform vs Attendance</div>

            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                style="width:100%;border-collapse:collapse;margin-bottom:18px;">
                <tr>
                    <th align="left" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Date</th>
                    <th align="right" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Platform</th>
                    <th align="right" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Attendance</th>
                    <th align="right" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Difference</th>
                    <th align="left" style="background-color:{BLUE};color:#ffffff;
                        font-family:Segoe UI,Arial,sans-serif;font-size:11px;font-weight:600;
                        letter-spacing:0.6px;text-transform:uppercase;padding:10px 14px;">Status</th>
                </tr>
                {attendance_rows_html}
            </table>
        </div>
        """

    total_incidents = len(compliance_df) + len(attendance_df)

    header_html = f"""
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
        style="width:100%;background-color:{BLUE};">
        <tr>
            <td style="padding:28px 40px;background-color:{BLUE};
                font-family:Segoe UI,Arial,sans-serif;color:#ffffff;">
                <div style="font-size:24px;font-weight:700;letter-spacing:-0.3px;color:#ffffff;">
                    ⏱️ TIME CONTROL PLATFORM
                    <span style="font-weight:400;opacity:0.85;">· INCIDENT REPORT</span>
                </div>
                <div style="font-size:14px;opacity:0.85;margin-top:6px;color:#ffffff;">
                    Time Tracking Compliance Report
                </div>
                <div style="margin-top:18px;font-size:12px;color:#ffffff;">
                    <span style="display:inline-block;margin-right:28px;">
                        <span style="text-transform:uppercase;letter-spacing:0.8px;opacity:0.75;font-size:11px;">Date</span>
                        <span style="font-weight:600;font-size:13px;margin-left:6px;">{pd.Timestamp.today().strftime('%m/%d/%Y')}</span>
                    </span>
                    <span style="display:inline-block;margin-right:28px;">
                        <span style="text-transform:uppercase;letter-spacing:0.8px;opacity:0.75;font-size:11px;">Period</span>
                        <span style="font-weight:600;font-size:13px;margin-left:6px;">{start_date} — {end_date}</span>
                    </span>
                    <span style="display:inline-block;">
                        <span style="text-transform:uppercase;letter-spacing:0.8px;opacity:0.75;font-size:11px;">Responsible</span>
                        <span style="font-weight:600;font-size:13px;margin-left:6px;">{employee_name}</span>
                    </span>
                </div>
            </td>
        </tr>
    </table>
    """

    kpi_html = f"""
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
        style="width:100%;background-color:#ffffff;border-bottom:1px solid {BORDER};">
        <tr>
            <td width="33%" valign="top" style="padding:24px 12px 24px 40px;">
                <div style="background:#f0f4f8;border-radius:6px;padding:16px 18px;">
                    <div style="font-size:26px;font-weight:700;color:{BLUE};
                        font-family:Segoe UI,Arial,sans-serif;">{total_incidents}</div>
                    <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.8px;
                        color:#6a7e9e;margin-top:4px;font-weight:600;
                        font-family:Segoe UI,Arial,sans-serif;">Total Incidents</div>
                </div>
            </td>
            <td width="33%" valign="top" style="padding:24px 12px;">
                <div style="background:#f0f4f8;border-radius:6px;padding:16px 18px;">
                    <div style="font-size:26px;font-weight:700;color:{BLUE};
                        font-family:Segoe UI,Arial,sans-serif;">{len(compliance_df)}</div>
                    <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.8px;
                        color:#6a7e9e;margin-top:4px;font-weight:600;
                        font-family:Segoe UI,Arial,sans-serif;">Compliance Issues</div>
                </div>
            </td>
            <td width="33%" valign="top" style="padding:24px 40px 24px 12px;">
                <div style="background:#f0f4f8;border-radius:6px;padding:16px 18px;">
                    <div style="font-size:26px;font-weight:700;color:{BLUE};
                        font-family:Segoe UI,Arial,sans-serif;">{len(attendance_df)}</div>
                    <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.8px;
                        color:#6a7e9e;margin-top:4px;font-weight:600;
                        font-family:Segoe UI,Arial,sans-serif;">Attendance Mismatches</div>
                </div>
            </td>
        </tr>
    </table>
    """

    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="X-UA-Compatible" content="IE=edge">
    <meta name="x-apple-disable-message-reformatting">
    <title>Time Control Platform - Incident Report</title>
</head>
<body style="margin:0;padding:0;background-color:#ffffff;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
        style="width:100%;background-color:#ffffff;">
        <tr>
            <td style="padding:0;">

                {header_html}

                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                    style="width:100%;background-color:#f8fafc;border-bottom:1px solid {BORDER};">
                    <tr>
                        <td style="padding:28px 40px;font-family:Segoe UI,Arial,sans-serif;">
                            <h2 style="font-size:20px;font-weight:600;margin:0 0 10px 0;color:#1a2a3a;">
                                Hello {employee_name.split()[0] if employee_name.split() else "Team"},
                            </h2>
                            <p style="font-size:14px;color:#3f5a78;line-height:1.65;margin:0 0 8px 0;">
                                As part of our continuous effort to improve time management, reporting accuracy,
                                and compliance across all tracking platforms, we are sharing the results identified
                                by the <strong>Time Control Platform</strong> for the period under review.
                            </p>
                            <p style="font-size:14px;color:#3f5a78;line-height:1.65;margin:0 0 8px 0;">
                                The purpose of this report is to help team members identify and correct any
                                time-tracking inconsistencies within <strong>24 hours</strong>, ensuring accurate
                                operational reporting and compliance with company standards.
                            </p>
                            <p style="font-size:14px;color:#1a2a3a;line-height:1.65;margin:0;font-weight:600;">
                                If corrections have already been completed, please disregard the corresponding observations.
                            </p>
                        </td>
                    </tr>
                </table>

                {kpi_html}

                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                    style="width:100%;background-color:#ffffff;">
                    <tr>
                        <td style="padding:24px 40px 8px 40px;">
                            {compliance_block}
                            {attendance_block}
                        </td>
                    </tr>
                </table>

                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                    style="width:100%;background-color:#ffffff;">
                    <tr>
                        <td style="padding:8px 40px 28px 40px;">
                            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                                style="width:100%;background-color:#f8fafc;border-radius:6px;">
                                <tr>
                                    <td style="padding:18px 22px;font-family:Segoe UI,Arial,sans-serif;">
                                        <div style="font-size:13px;color:#1a2a3a;text-transform:uppercase;
                                            letter-spacing:0.6px;font-weight:700;">📌 Notes</div>
                                        <ul style="margin:10px 0 0 18px;color:#4a6a8a;font-size:13px;line-height:1.8;">
                                            <li style="margin-bottom:4px;">Employees not listed in this report are considered <strong>fully compliant</strong> for the evaluated period.</li>
                                            <li style="margin-bottom:4px;">Approved novelties, scheduled holidays, vacations, and authorized exceptions are <strong>automatically considered</strong> by the system when calculating compliance.</li>
                                            <li style="margin-bottom:4px;">This report is generated automatically by the <strong>Time Control Platform</strong>.</li>
                                        </ul>
                                    </td>
                                </tr>
                            </table>
                        </td>
                    </tr>
                </table>

                <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                    style="width:100%;background-color:{BLUE};">
                    <tr>
                        <td style="padding:22px 40px;text-align:center;background-color:{BLUE};
                            font-family:Segoe UI,Arial,sans-serif;color:#ffffff;">
                            <div style="font-size:12px;opacity:0.9;margin-bottom:4px;">
                                Time Control Platform · This report has been automatically generated
                            </div>
                            <div style="font-size:12px;opacity:0.9;margin-bottom:4px;">
                                Quality Control &amp; Efficiency · Community Law Group
                            </div>
                            <div style="font-size:10px;opacity:0.65;margin-top:6px;">
                                © {pd.Timestamp.today().year} Community Law Group · All rights reserved
                            </div>
                        </td>
                    </tr>
                </table>

            </td>
        </tr>
    </table>
</body>
</html>
"""


@st.cache_data
def process_files(
    toggl_file,
    camplegal_file,
    smokeball_file,
    resources_file,
    novelties_file,
    clg_novelties_file,
    start_date,
    end_date,
):
    df_toggl = pd.read_excel(toggl_file, sheet_name="DataBaseToggl", engine="openpyxl")
    df_camplegal = pd.read_excel(camplegal_file, sheet_name="Time entries", engine="openpyxl")
    df_smokeball = pd.read_excel(smokeball_file, sheet_name="Entries", engine="openpyxl")
    df_names = pd.read_excel(resources_file, sheet_name="Names", engine="openpyxl")
    df_novelties = pd.read_excel(novelties_file, sheet_name="Novedades", engine="openpyxl")
    df_clg_novelties = pd.read_excel(clg_novelties_file, sheet_name="Novedades", engine="openpyxl")
    df_special_days = pd.read_excel(novelties_file, sheet_name="Novedades 2", engine="openpyxl")
    df_clg_special_days = pd.read_excel(clg_novelties_file, sheet_name="Novedades 2", engine="openpyxl")

    df_novelties["Fecha Inicio"] = pd.to_datetime(df_novelties["Fecha Inicio"], errors="coerce")
    df_novelties["Fecha Fin"] = pd.to_datetime(df_novelties["Fecha Fin"], errors="coerce")
    df_clg_novelties["Fecha Inicio"] = pd.to_datetime(df_clg_novelties["Fecha Inicio"], errors="coerce")
    df_clg_novelties["Fecha Fin"] = pd.to_datetime(df_clg_novelties["Fecha Fin"], errors="coerce")

    df_special_days["Fecha"] = pd.to_datetime(df_special_days["Fecha"], errors="coerce")
    df_clg_special_days["Fecha"] = pd.to_datetime(df_clg_special_days["Fecha"], errors="coerce")

    df_special_days["PERSONA_NORMALIZADA"] = df_special_days["Persona"].astype(str).apply(normalize_name)
    df_special_days["TIPO_NORMALIZADO"] = df_special_days["Tipo de Novedad"].astype(str).str.upper().str.strip()

    df_clg_special_days["PERSONA_NORMALIZADA"] = df_clg_special_days["Persona"].astype(str).apply(normalize_name)
    df_clg_special_days["TIPO_NORMALIZADO"] = df_clg_special_days["Tipo de Novedad"].astype(str).str.upper().str.strip()

    df_clg_novelties["PERSONA_NORMALIZADA"] = df_clg_novelties["Persona"].astype(str).apply(normalize_name)

    user_map = build_user_mapping(df_names)

    df_toggl["NORMALIZED_MEMBER"] = df_toggl["Member"].astype(str).apply(normalize_name)
    df_toggl["USER_CORRECT"] = df_toggl["NORMALIZED_MEMBER"].map(user_map).fillna(df_toggl["Member"])

    df_camplegal["NORMALIZED_MEMBER"] = df_camplegal["Staff Name"].astype(str).apply(normalize_name)
    df_camplegal["USER_CORRECT"] = df_camplegal["NORMALIZED_MEMBER"].map(user_map).fillna(df_camplegal["Staff Name"])

    df_smokeball["NORMALIZED_MEMBER"] = df_smokeball["Name"].astype(str).apply(normalize_name)
    df_smokeball["USER_CORRECT"] = df_smokeball["NORMALIZED_MEMBER"].map(user_map).fillna(df_smokeball["Name"])

    df_toggl["Date1"] = pd.to_datetime(df_toggl["Date1"], errors="coerce")
    df_camplegal["Date1"] = pd.to_datetime(df_camplegal["Date"], errors="coerce")
    df_smokeball["Date1"] = pd.to_datetime(df_smokeball["Date"], errors="coerce")

    start_dt = pd.to_datetime(start_date)
    end_dt = (pd.to_datetime(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1))

    df_toggl = df_toggl[(df_toggl["Date1"] >= start_dt) & (df_toggl["Date1"] <= end_dt)]
    df_camplegal = df_camplegal[(df_camplegal["Date1"] >= start_dt) & (df_camplegal["Date1"] <= end_dt)]
    df_smokeball = df_smokeball[(df_smokeball["Date1"] >= start_dt) & (df_smokeball["Date1"] <= end_dt)]

    df_toggl["Hours"] = df_toggl["Duration"].apply(convert_duration_to_hours)
    df_camplegal["Hours"] = pd.to_numeric(df_camplegal["Hours Spent"], errors="coerce").fillna(0)
    df_smokeball["Hours"] = pd.to_numeric(df_smokeball["Hours"], errors="coerce").fillna(0)

    df_toggl["Activity"] = df_toggl["Project (Activity)"]
    df_toggl["Source"] = "Toggl"

    df_camplegal["Activity"] = df_camplegal["Activity"].astype(str)
    df_camplegal["Source"] = "Camp Legal"

    df_smokeball["Activity"] = df_smokeball["Subject"].astype(str)
    df_smokeball["Source"] = "Smokeball"

    df_toggl_std = df_toggl[["Date1", "USER_CORRECT", "Hours", "Activity", "Source"]].copy()
    df_camplegal_std = df_camplegal[["Date1", "USER_CORRECT", "Hours", "Activity", "Source"]].copy()
    df_smokeball_std = df_smokeball[["Date1", "USER_CORRECT", "Hours", "Activity", "Source"]].copy()

    df_all_time = pd.concat([df_toggl_std, df_camplegal_std, df_smokeball_std], ignore_index=True)

    df_all_time["Work_Date"] = pd.to_datetime(df_all_time["Date1"]).dt.floor("D")

    daily_report = (
        df_all_time
        .groupby(["Work_Date", "USER_CORRECT"], as_index=False)
        .agg(Total_Hours=("Hours", "sum"))
    )

    daily_report["Total_Hours"] = daily_report["Total_Hours"].round(2)
    daily_report["Status"] = "See Compliance Engine"

    employee_info = (
        df_names[["NAME CORRECT", "COMPANY", "DEPARTMENT", "TEAM", "EMAIL", "COPY_EMAIL_SB", "COPY_EMAIL_TG", "COPY_EMAIL_CL"]]
        .drop_duplicates(subset=["NAME CORRECT"])
    )

    daily_report = daily_report.merge(
        employee_info,
        left_on="USER_CORRECT",
        right_on="NAME CORRECT",
        how="left",
    )

    users_summary = (
        df_all_time
        .groupby("USER_CORRECT")
        .agg(Total_Hours=("Hours", "sum"), Entries=("Hours", "count"))
        .reset_index()
    )

    users_summary["Total_Hours"] = users_summary["Total_Hours"].round(2)

    users_summary = users_summary.merge(
        employee_info,
        left_on="USER_CORRECT",
        right_on="NAME CORRECT",
        how="left",
    )

    users_summary = users_summary.sort_values("Total_Hours", ascending=False)

    detail_report = df_all_time.copy()

    active_users = df_names[
        df_names["USER STATUS"].astype(str).str.upper().eq("ACTIVE")
    ]["NAME CORRECT"].dropna().unique()

    company_map = dict(zip(df_names["NAME CORRECT"], df_names["COMPANY"]))
    contract_map = dict(zip(df_names["NAME CORRECT"], df_names["TYPE OF CONTRACT"]))

    all_dates = pd.date_range(start=start_date, end=end_date, freq="D")
    compliance_records = []

    for current_day in all_dates:
        weekday = current_day.weekday()

        for user in active_users:
            normalized_user = normalize_name(user)
            user_company = str(company_map.get(user, "")).upper().strip()
            user_contract = normalize_name(contract_map.get(user, ""))
            required_hours = 0
            holiday_assignments = pd.DataFrame()

            holiday_user = df_special_days[
                (df_special_days["PERSONA_NORMALIZADA"] == normalized_user)
                & (df_special_days["TIPO_NORMALIZADO"] == "FESTIVO")
                & (df_special_days["Fecha"].dt.date == current_day.date())
            ]

            if len(holiday_user) > 0:
                continue

            holiday_assignments = df_special_days[
                (df_special_days["PERSONA_NORMALIZADA"] == "TODOS")
                & (df_special_days["TIPO_NORMALIZADO"] == "FESTIVO")
                & (df_special_days["Fecha"].dt.date == current_day.date())
            ]

            is_holiday = len(holiday_assignments) > 0

            if is_holiday:
                holiday_worker = df_special_days[
                    (df_special_days["PERSONA_NORMALIZADA"] == normalized_user)
                    & (df_special_days["TIPO_NORMALIZADO"] == "FESTIVO_PROGRAMADO")
                    & (df_special_days["Fecha"].dt.date == current_day.date())
                ]
                if len(holiday_worker) > 0:
                    required_hours = 8
                else:
                    required_hours = 0
            else:
                if weekday <= 4:
                    required_hours = 8
                elif weekday == 5:
                    if user_company == "MAX":
                        saturday_user = df_special_days[
                            (df_special_days["PERSONA_NORMALIZADA"] == normalized_user)
                            & (df_special_days["Fecha"].dt.date == current_day.date())
                        ]
                        if len(saturday_user) > 0:
                            required_hours = 4
                        else:
                            required_hours = 0
                    elif user_company == "CLG":
                        clg_saturday_user = df_clg_special_days[
                            (df_clg_special_days["PERSONA_NORMALIZADA"] == normalized_user)
                            & (df_clg_special_days["TIPO_NORMALIZADO"] == "SABADO")
                            & (df_clg_special_days["Fecha"].dt.date == current_day.date())
                        ]
                        if len(clg_saturday_user) > 0:
                            required_hours = 8
                        else:
                            required_hours = 0
                    else:
                        required_hours = 0
                else:
                    required_hours = 0

            is_service_contract = "PRESTACION" in user_contract

            if required_hours == 0:
                continue

            day_record = daily_report[
                (daily_report["USER_CORRECT"] == user)
                & (daily_report["Work_Date"].dt.date == current_day.date())
            ]

            worked_hours = 0.0
            if len(day_record) > 0:
                worked_hours = float(day_record["Total_Hours"].sum())

            novelty = get_novelty_status(user, current_day, df_novelties)

            if novelty is None and user_company == "CLG":
                clg_novelty = df_clg_novelties[
                    (df_clg_novelties["PERSONA_NORMALIZADA"] == normalized_user)
                    & (current_day >= df_clg_novelties["Fecha Inicio"])
                    & (current_day <= df_clg_novelties["Fecha Fin"])
                ]
                if len(clg_novelty) > 0:
                    novelty = str(clg_novelty.iloc[0]["Tipo de Novedad"])

            if is_service_contract:
                status = "🟣 Prestación de servicio"
            elif novelty is not None:
                status = f"🟡 {novelty}"
            elif worked_hours == 0:
                status = "❌ No registró tiempo"
            elif required_hours == 4:
                if worked_hours >= 3.5:
                    status = "✅ Cumple"
                else:
                    status = "❌ Horas insuficientes"
            elif worked_hours < required_hours:
                status = "❌ Horas insuficientes"
            else:
                status = "✅ Cumple"

            compliance_records.append(
                {
                    "Date": current_day.date(),
                    "Weekday": weekday,
                    "User": user,
                    "Hours Worked": round(worked_hours, 2),
                    "Hours Required": required_hours,
                    "Novelty": novelty,
                    "Status": status,
                    "Holiday Count": len(holiday_assignments),
                    "Current Day": current_day.date(),
                }
            )

    compliance_engine = pd.DataFrame(compliance_records)

    compliance_summary = (
        compliance_engine
        .groupby("User")
        .agg(
            Total_Hours=("Hours Worked", "sum"),
            Days_Evaluated=("Date", "count"),
        )
        .reset_index()
    )

    success_counts = (
        compliance_engine[
            compliance_engine["Status"].isin(["✅ Cumple", "🟣 Prestación de servicio"])
        ]
        .groupby("User")
        .size()
    )

    failure_counts = (
        compliance_engine[
            compliance_engine["Status"].isin(["❌ No registró tiempo", "❌ Horas insuficientes"])
        ]
        .groupby("User")
        .size()
    )

    novelty_counts = (
        compliance_engine[
            compliance_engine["Status"].astype(str).str.startswith("🟡")
        ]
        .groupby("User")
        .size()
    )

    compliance_summary["Compliant_Days"] = compliance_summary["User"].map(success_counts).fillna(0)
    compliance_summary["Non_Compliant_Days"] = compliance_summary["User"].map(failure_counts).fillna(0)
    compliance_summary["Justified_Days"] = compliance_summary["User"].map(novelty_counts).fillna(0)

    daily_status = (
        compliance_engine
        .sort_values("Date")
        .groupby("User")
        .apply(
            lambda df: " | ".join(
                [f"{d.strftime('%m/%d')} {s}" for d, s in zip(df["Date"], df["Status"])]
            )
        )
    )

    compliance_summary["Daily_Status"] = compliance_summary["User"].map(daily_status).fillna("")

    failed_dates = (
        compliance_engine[
            compliance_engine["Status"].isin(["❌ No registró tiempo", "❌ Horas insuficientes"])
        ]
        .groupby("User")["Date"]
        .apply(lambda dates: ", ".join(d.strftime("%m/%d") for d in dates))
    )

    compliance_summary["Failed_Dates"] = compliance_summary["User"].map(failed_dates).fillna("None")

    return daily_report, detail_report, users_summary, compliance_engine, compliance_summary, employee_info, user_map


# ==================================================
# HEADER
# ==================================================

st.title("⏱️ Time Control Platform")
st.markdown("### Final Phase - Toggl - Camp Legal - Smokeball Validation")


# ==================================================
# SIDEBAR
# ==================================================

st.sidebar.header("Upload Files")

resources_file = st.sidebar.file_uploader("Power BI Resources", type=["xlsx"])
toggl_file = st.sidebar.file_uploader("Toggl File", type=["xlsx"])
novelties_file = st.sidebar.file_uploader("HR Novelties", type=["xlsx"])
clg_novelties_file = st.sidebar.file_uploader("CLG Novelties", type=["xlsx"])
camplegal_file = st.sidebar.file_uploader("Camp Legal", type=["xlsx"])
smokeball_file = st.sidebar.file_uploader("Smokeball", type=["xlsx"])
attendance_file = st.sidebar.file_uploader("ADP & UAttend", type=["xlsx"])

st.sidebar.divider()

start_date = st.sidebar.date_input("Start Date")
end_date = st.sidebar.date_input("End Date")


# ==================================================
# PROCESS
# ==================================================

if (
    resources_file
    and toggl_file
    and novelties_file
    and camplegal_file
    and smokeball_file
    and clg_novelties_file
    and attendance_file
):
    (
        daily_report,
        detail_report,
        users_summary,
        compliance_engine,
        compliance_summary,
        employee_info,
        user_map,
    ) = process_files(
        toggl_file,
        camplegal_file,
        smokeball_file,
        resources_file,
        novelties_file,
        clg_novelties_file,
        start_date,
        end_date,
    )

    attendance_comparison = pd.DataFrame()
    justified_records = pd.DataFrame()

    df_uatt = pd.read_excel(attendance_file, sheet_name="NewUATT", engine="openpyxl")
    df_adp = pd.read_excel(attendance_file, sheet_name="NewADP", engine="openpyxl")

    attendance_uatt = df_uatt[["DATE", "Corrected Name", "Hours worked"]].copy()
    attendance_uatt.columns = ["Date", "User", "Attendance_Hours"]

    attendance_adp = df_adp[["Date", "Corrected Name", "Hours worked"]].copy()
    attendance_adp.columns = ["Date", "User", "Attendance_Hours"]

    attendance_all = pd.concat([attendance_uatt, attendance_adp], ignore_index=True)

    attendance_all["Date"] = pd.to_datetime(attendance_all["Date"], errors="coerce").dt.floor("D")
    attendance_all["Attendance_Hours"] = pd.to_numeric(attendance_all["Attendance_Hours"], errors="coerce").fillna(0)

    attendance_all = attendance_all[
        (attendance_all["Date"] >= pd.to_datetime(start_date))
        & (attendance_all["Date"] <= (pd.to_datetime(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)))
    ]

    platform_hours = daily_report[["Work_Date", "USER_CORRECT", "Total_Hours"]].copy()
    platform_hours["Date"] = pd.to_datetime(platform_hours["Work_Date"]).dt.floor("D")
    platform_hours = platform_hours[["Date", "USER_CORRECT", "Total_Hours"]].rename(
        columns={"USER_CORRECT": "User", "Total_Hours": "Platform_Hours"}
    )

    attendance_all["NORMALIZED_USER"] = attendance_all["User"].astype(str).apply(normalize_name)
    attendance_all["USER_CORRECT"] = attendance_all["NORMALIZED_USER"].map(user_map).fillna(attendance_all["User"])

    platform_hours["NORMALIZED_USER"] = platform_hours["User"].astype(str).apply(normalize_name)
    platform_hours["USER_CORRECT"] = platform_hours["NORMALIZED_USER"].map(user_map).fillna(platform_hours["User"])

    attendance_comparison = attendance_all.merge(
        platform_hours,
        on=["Date", "USER_CORRECT"],
        how="left",
    )

    attendance_comparison.rename(columns={"USER_CORRECT": "User"}, inplace=True)

    attendance_comparison["Platform_Hours"] = attendance_comparison["Platform_Hours"].fillna(0)

    attendance_comparison["Difference_Hours"] = (
        attendance_comparison["Platform_Hours"] - attendance_comparison["Attendance_Hours"]
    )

    attendance_comparison["Difference_Pct"] = (
        attendance_comparison["Difference_Hours"]
        .abs()
        .div(attendance_comparison["Attendance_Hours"].replace(0, np.nan))
        * 100
    )

    attendance_comparison["Status"] = np.where(
        attendance_comparison["Difference_Pct"] <= 10,
        "✅ Match",
        "🚨 Review",
    )

    attendance_comparison["Justified"] = "NO"

    justified_records = compliance_engine[
        compliance_engine["Status"].isin(["🟣 Prestación de servicio"])
        | (compliance_engine["Status"].astype(str).str.startswith("🟡"))
    ].copy()

    justified_records = justified_records[["Date", "User", "Status", "Hours Worked"]].drop_duplicates()
    justified_records["Date"] = pd.to_datetime(justified_records["Date"], errors="coerce").dt.floor("D")
    justified_records["USER_KEY"] = justified_records["User"].astype(str).apply(normalize_name)

    attendance_comparison["Date"] = pd.to_datetime(attendance_comparison["Date"], errors="coerce").dt.floor("D")
    attendance_comparison["USER_KEY"] = attendance_comparison["User"].astype(str).apply(normalize_name)

    attendance_comparison = attendance_comparison.merge(
        justified_records.assign(Justified="YES"),
        on=["Date", "USER_KEY"],
        how="left",
        suffixes=("", "_RRHH"),
    )

    attendance_comparison["Justified"] = np.where(
        attendance_comparison["Justified_RRHH"] == "YES",
        "YES",
        "NO",
    )

    justified_lookup = (
        justified_records
        .drop_duplicates(subset=["Date", "User"])
        .set_index(["Date", "User"])["Status"]
        .to_dict()
    )

    attendance_comparison["Justification_Status"] = attendance_comparison.apply(
        lambda row: justified_lookup.get((row["Date"], normalize_name(row["User"]))),
        axis=1,
    )

    attendance_comparison["Status"] = np.where(
        attendance_comparison["Justified"] == "YES",
        attendance_comparison["Justification_Status"],
        attendance_comparison["Status"],
    )

    attendance_comparison.drop(columns=["Justified_RRHH"], inplace=True, errors="ignore")

    attendance_justified = justified_records.copy()
    attendance_justified["Attendance_Hours"] = np.nan
    attendance_justified["Platform_Hours"] = attendance_justified["Hours Worked"]
    attendance_justified["Difference_Hours"] = np.nan
    attendance_justified["Difference_Pct"] = np.nan
    attendance_justified["Justified"] = "YES"

    attendance_justified.drop(columns=["Hours Worked"], inplace=True, errors="ignore")

    attendance_justified = attendance_justified[
        ["Date", "User", "Attendance_Hours", "Platform_Hours", "Difference_Hours", "Difference_Pct", "Status", "Justified"]
    ]

    attendance_comparison = pd.concat([attendance_comparison, attendance_justified], ignore_index=True)

    attendance_comparison = (
        attendance_comparison
        .sort_values(["Date", "User"])
        .drop_duplicates(subset=["Date", "User"], keep="last")
    )

    total_users = users_summary["USER_CORRECT"].nunique()
    compliant_days = len(compliance_engine[compliance_engine["Status"] == "✅ Cumple"])
    non_compliant_days = len(
        compliance_engine[
            compliance_engine["Status"].isin(["❌ No registró tiempo", "❌ Horas insuficientes"])
        ]
    )
    justified_days = len(
        compliance_engine[compliance_engine["Status"].astype(str).str.startswith("🟡")]
    )
    total_hours = round(users_summary["Total_Hours"].sum(), 2)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("👥 Users", total_users)
    c2.metric("✅ Compliant Days", compliant_days)
    c3.metric("❌ Non-Compliant Days", non_compliant_days)
    c4.metric("🟡 Justified", justified_days)
    c5.metric("⏱️ Total Hours", total_hours)

    non_compliance = compliance_engine[
        compliance_engine["Status"].isin(["❌ No registró tiempo", "❌ Horas insuficientes"])
    ]

    attendance_issues = attendance_comparison[
        (attendance_comparison["Status"] == "🚨 Review")
        & (attendance_comparison["Justified"] == "NO")
    ].copy()

    attendance_issues["Incident_Type"] = "🚨 Attendance Mismatch"
    attendance_issues = attendance_issues.rename(columns={"Status": "Incident_Status"})
    attendance_issues = attendance_issues[["Date", "User", "Incident_Type", "Incident_Status"]]

    compliance_issues = non_compliance.copy()
    compliance_issues["Incident_Type"] = "🚨 Compliance Issue"
    compliance_issues = compliance_issues.rename(columns={"Status": "Incident_Status"})
    compliance_issues = compliance_issues[["Date", "User", "Incident_Type", "Incident_Status"]]

    all_incidents = pd.concat([compliance_issues, attendance_issues], ignore_index=True)
    all_incidents["Date"] = pd.to_datetime(all_incidents["Date"], errors="coerce").dt.floor("D")

    incident_source = all_incidents.groupby("User")["Incident_Type"].agg(lambda x: sorted(set(x)))

    source_map = {}
    for user, incident_types in incident_source.items():
        has_compliance = "🚨 Compliance Issue" in incident_types
        has_attendance = "🚨 Attendance Mismatch" in incident_types

        if has_compliance and has_attendance:
            source_map[user] = "Mixed"
        elif has_compliance:
            source_map[user] = "Compliance"
        elif has_attendance:
            source_map[user] = "Attendance"
        else:
            source_map[user] = "Unknown"

    notification_queue = (
        all_incidents
        .groupby("User")
        .agg(Incidents=("Date", "count"))
        .reset_index()
    )

    notification_queue["Source"] = notification_queue["User"].map(source_map)

    notification_queue = notification_queue.merge(
        employee_info,
        left_on="User",
        right_on="NAME CORRECT",
        how="left",
    )

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
        [
            "🚨 Compliance Engine",
            "📋 Activity Detail",
            "👥 Users Summary",
            "📊 Compliance Summary",
            "🕒 Attendance Match",
            "📧 Notifications Center",
        ]
    )

    with tab1:
        st.subheader("Compliance Engine")

        compliance_filter = st.selectbox(
            "Compliance Status",
            ["All", "✅ Compliant", "❌ No time logged", "❌ Insufficient hours"],
        )

        compliance_filter_internal = {
            "✅ Compliant": "✅ Cumple",
            "❌ No time logged": "❌ No registró tiempo",
            "❌ Insufficient hours": "❌ Horas insuficientes",
        }.get(compliance_filter, compliance_filter)

        compliance_users = sorted(compliance_engine["User"].dropna().unique().tolist())
        selected_compliance_user = st.selectbox("Search User", ["All Users"] + compliance_users)

        engine = compliance_engine.copy()
        if compliance_filter_internal != "All":
            engine = engine[engine["Status"] == compliance_filter_internal]
        if selected_compliance_user != "All Users":
            engine = engine[engine["User"] == selected_compliance_user]

        engine_display = engine[["Date", "User", "Hours Worked", "Novelty", "Status"]].copy()
        engine_display["Status"] = translate_status_series(engine_display["Status"])

        st.dataframe(engine_display, use_container_width=True)

        st.markdown("---")

        st.subheader("🚨 Non-Compliant Records")

        non_compliance_display = non_compliance[["Date", "User", "Hours Worked", "Status"]].copy()
        non_compliance_display["Status"] = translate_status_series(non_compliance_display["Status"])

        st.dataframe(non_compliance_display, use_container_width=True)

    with tab2:
        st.subheader("Activity Detail")

        users_list = sorted(detail_report["USER_CORRECT"].dropna().unique().tolist())
        selected_user = st.selectbox("Search User", ["All Users"] + users_list)

        detail_view = detail_report.copy()
        if selected_user != "All Users":
            detail_view = detail_view[detail_view["USER_CORRECT"] == selected_user]

        st.dataframe(
            detail_view[["Date1", "USER_CORRECT", "Activity", "Hours", "Source"]],
            use_container_width=True,
        )

    with tab3:
        st.subheader("Total Hours by User")
        st.dataframe(
            users_summary[["USER_CORRECT", "COMPANY", "DEPARTMENT", "TEAM", "Entries", "Total_Hours"]],
            use_container_width=True,
        )

        fig_users = px.bar(
            users_summary.head(25),
            x="USER_CORRECT",
            y="Total_Hours",
            title="Top Users by Hours",
        )
        st.plotly_chart(fig_users, use_container_width=True)

    with tab4:
        st.subheader("Compliance Summary By User")
        summary_view = compliance_summary.copy()

        summary_users = sorted(summary_view["User"].dropna().unique().tolist())
        selected_summary_user = st.selectbox("Search User (Summary)", ["All Users"] + summary_users)

        if selected_summary_user != "All Users":
            summary_view = summary_view[summary_view["User"] == selected_summary_user]

        cols_per_row = 6

        for i in range(0, len(summary_view), cols_per_row):
            cols = st.columns(cols_per_row)

            for j in range(cols_per_row):
                if i + j >= len(summary_view):
                    continue

                row = summary_view.iloc[i + j]
                non_compliant = int(row["Non_Compliant_Days"])
                icon = "❌" if non_compliant > 0 else "✅"

                with cols[j]:
                    card_background = "#e8f5e9" if non_compliant == 0 else "#fdeaea"
                    card_border = "#2e7d32" if non_compliant == 0 else "#d32f2f"

                    st.markdown(
                        f"""
                        <div style="
                            background: {card_background};
                            border: 2px solid {card_border};
                            border-radius: 12px;
                            padding: 10px;
                            margin-bottom: 10px;
                        ">
                            <b>{icon} {row['User']}</b><br><br>
                            ⏱️ {row['Total_Hours']:.2f} hrs<br>
                            📅 {int(row['Days_Evaluated'])} days<br>
                            ✅ {int(row['Compliant_Days'])}<br>
                            ❌ {int(row['Non_Compliant_Days'])}<br>
                            🟡 {int(row['Justified_Days'])}<br>
                            <hr>
                            <b>Incidents:</b><br>
                            {row['Failed_Dates']}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

    with tab5:
        st.subheader("Platform vs Attendance")

        if len(attendance_comparison) > 0:
            attendance_users = sorted(
                attendance_comparison["User"].dropna().unique().tolist()
            )

            selected_attendance_user = st.selectbox(
                "Search User",
                ["All Users"] + attendance_users,
                key="attendance_user_filter",
            )

            attendance_view = attendance_comparison.copy()

            if selected_attendance_user != "All Users":
                attendance_view = attendance_view[
                    attendance_view["User"] == selected_attendance_user
                ]

            attendance_view_display = attendance_view[
                [
                    "Date", "User", "Attendance_Hours", "Platform_Hours",
                    "Difference_Hours", "Difference_Pct", "Status", "Justified",
                ]
            ].copy()
            attendance_view_display["Status"] = translate_status_series(attendance_view_display["Status"])

            st.dataframe(attendance_view_display, use_container_width=True)
        else:
            st.info("Upload the ADP & UAttend file to enable comparison.")

    with tab6:
        st.subheader("📧 Notifications Center")

        send_mode = st.radio(
            "Email Mode",
            [
                "TEST",
                "QUALITY TEAM",
                "PRODUCTION",
            ],
            horizontal=True,
        )

        if len(notification_queue) == 0:
            st.success("🎉 No users require notifications.")
        else:
            excluded_users = st.multiselect(
                "Exclude users from notifications",
                sorted(notification_queue["User"].dropna().unique().tolist()),
            )

            notification_view = notification_queue[
                ~notification_queue["User"].isin(excluded_users)
            ]

            st.dataframe(
                notification_view[["User", "Incidents", "Source", "EMAIL"]],
                use_container_width=True,
            )

            st.divider()

            # ------------------------------------------------------------
            # Send strategy selector
            # ------------------------------------------------------------
            send_strategy = st.radio(
                "Send Strategy",
                [
                    "One by one (preview + send)",
                    "Send ALL individually",
                    "QUALITY TEAM consolidated summary",
                ],
                horizontal=True,
            )

            # Helper to resolve recipients per mode
            def resolve_recipients(record):
                company = str(record.get("COMPANY", "")).upper().strip()

                if send_mode == "TEST":
                    dest = "data.analyst7@communitylawgroup.com"
                    ccs = []
                elif send_mode == "QUALITY TEAM":
                    dest = "data.analyst7@communitylawgroup.com"
                    ccs = [
                        "hrcoordinator@communitylawgroup.com",
                        "astrid@communitylawgroup.com",
                        "diana.lopez@communitylawgroup.com",
                        "katterine@communitylawgroup.com",
                    ]
                else:  # PRODUCTION
                    dest = record["EMAIL"]
                    ccs = ["katterine@communitylawgroup.com"]
                    if company == "CLG":
                        ccs.append("diana.lopez@communitylawgroup.com")
                    elif company == "MAX":
                        ccs.append("astrid@communitylawgroup.com")

                return dest, ccs

            def build_subject():
                if send_mode == "PRODUCTION":
                    return "Time Control Platform - Non-Compliance Alert"
                return f"[{send_mode}] Time Control Platform - Non-Compliance Alert"

            def build_body_for_user(user_name):
                compliance_df_for_email = compliance_engine[
                    (compliance_engine["User"] == user_name)
                    & (
                        compliance_engine["Status"].isin(
                            ["❌ No registró tiempo", "❌ Horas insuficientes"]
                        )
                    )
                ].copy()

                attendance_df_for_email = attendance_comparison[
                    (attendance_comparison["User"] == user_name)
                    & (attendance_comparison["Status"] == "🚨 Review")
                ].copy()

                return generate_email_html(
                    employee_name=user_name,
                    compliance_df=compliance_df_for_email,
                    attendance_df=attendance_df_for_email,
                    start_date=start_date,
                    end_date=end_date,
                )

            # ============================================================
            # STRATEGY 1: ONE BY ONE (preview + send)
            # ============================================================
            if send_strategy == "One by one (preview + send)":

                selected_notification_user = st.selectbox(
                    "Preview Email",
                    sorted(notification_view["User"].dropna().unique().tolist()),
                )

                preview_record = notification_view[
                    notification_view["User"] == selected_notification_user
                ].iloc[0]

                st.info(f"Source: {preview_record['Source']}")

                destination_email, final_cc = resolve_recipients(preview_record)
                subject = build_subject()
                body = build_body_for_user(selected_notification_user)

                st.markdown("### Email Preview")
                st.text_input("TO", value=destination_email, disabled=True)
                st.info(f"Current mode: {send_mode}")

                if send_mode != "PRODUCTION":
                    st.info(f"Original recipient: {preview_record['EMAIL']}")

                st.text_area("CC", value="; ".join(final_cc), height=80, disabled=True)
                st.text_input("SUBJECT", value=subject, disabled=True)

                st.markdown("### Email Preview (rendered)")
                st.components.v1.html(body, height=1100, scrolling=True)

                st.markdown("### Email Preview (raw HTML)")
                st.text_area("BODY (raw HTML)", value=body, height=250)

                st.divider()

                if st.button("📧 Send Email"):

                    success, message = send_test_email(
                        recipient=destination_email,
                        subject=subject,
                        body=body,
                        cc_recipients=final_cc,
                    )

                    if success:
                        st.success(f"✅ Email sent successfully ({send_mode} mode).")
                    else:
                        st.error(f"❌ SMTP Error: {message}")

            # ============================================================
            # STRATEGY 2: SEND ALL INDIVIDUALLY
            # ============================================================
            elif send_strategy == "Send ALL individually":

                st.warning(
                    f"⚠️ This will send {len(notification_view)} individual emails "
                    f"in **{send_mode}** mode. Review the table above before proceeding."
                )

                if st.button("📧 Send ALL Emails"):

                    progress = st.progress(0)
                    results_placeholder = st.empty()
                    results = []

                    users_to_send = (
                        notification_view["User"].dropna().unique().tolist()
                    )

                    for idx, user_name in enumerate(users_to_send):

                        record = notification_view[
                            notification_view["User"] == user_name
                        ].iloc[0]

                        destination_email, final_cc = resolve_recipients(record)
                        subject = build_subject()
                        body = build_body_for_user(user_name)

                        success, message = send_test_email(
                            recipient=destination_email,
                            subject=subject,
                            body=body,
                            cc_recipients=final_cc,
                        )

                        results.append(
                            {
                                "User": user_name,
                                "Recipient": destination_email,
                                "Status": "✅ Sent" if success else f"❌ {message}",
                            }
                        )

                        progress.progress((idx + 1) / len(users_to_send))
                        results_placeholder.dataframe(
                            pd.DataFrame(results), use_container_width=True
                        )

                    st.success(
                        f"✅ Batch finished: "
                        f"{sum(1 for r in results if r['Status'] == '✅ Sent')} sent / "
                        f"{len(results)} total."
                    )

            # ============================================================
            # STRATEGY 3: QUALITY TEAM CONSOLIDATED SUMMARY
            # ============================================================
            elif send_strategy == "QUALITY TEAM consolidated summary":

                st.info(
                    "📊 A single consolidated email will be sent to the QUALITY TEAM "
                    "with all users and all incidents. This is independent of the "
                    "selected Email Mode, but the mode is shown for reference."
                )

                summary_recipient = "data.analyst7@communitylawgroup.com"
                summary_cc = [
                    "hrcoordinator@communitylawgroup.com",
                    "astrid@communitylawgroup.com",
                    "diana.lopez@communitylawgroup.com",
                    "katterine@communitylawgroup.com",
                ]
                summary_subject = (
                    f"[{send_mode}] Time Control Platform - Consolidated Incident Summary"
                )

                # Build consolidated HTML — one section per user, clear incident tables
                user_blocks_html = ""

                for idx, (_, rec) in enumerate(notification_view.iterrows()):

                    user_name = rec["User"]
                    company = str(rec.get("COMPANY", "") or "").strip()
                    department = str(rec.get("DEPARTMENT", "") or "").strip()

                    comp_df = compliance_engine[
                        (compliance_engine["User"] == user_name)
                        & (
                            compliance_engine["Status"].isin(
                                ["❌ No registró tiempo", "❌ Horas insuficientes"]
                            )
                        )
                    ].copy()

                    att_df = attendance_comparison[
                        (attendance_comparison["User"] == user_name)
                        & (attendance_comparison["Status"] == "🚨 Review")
                    ].copy()

                    # --- Compliance incidents rows ---
                    comp_rows = ""
                    if len(comp_df) > 0:
                        comp_df = comp_df.sort_values("Date")
                        for i, (_, r) in enumerate(comp_df.iterrows()):
                            bg = "#ffffff" if i % 2 == 0 else "#fafbfd"
                            try:
                                req = float(r["Hours Required"])
                            except Exception:
                                req = 0.0
                            try:
                                worked = float(r["Hours Worked"])
                            except Exception:
                                worked = 0.0
                            missing = max(req - worked, 0.0)
                            status_txt = translate_status(r["Status"])
                            comp_rows += (
                                f'<tr>'
                                f'<td style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;color:#2a3a4a;">'
                                f'{pd.to_datetime(r["Date"]).strftime("%m/%d/%Y")}</td>'
                                f'<td align="right" style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;color:#2a3a4a;">{req:.2f}</td>'
                                f'<td align="right" style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;color:#2a3a4a;">{worked:.2f}</td>'
                                f'<td align="right" style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;font-weight:600;color:#c0392b;">{missing:.2f}</td>'
                                f'<td style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;color:#2a3a4a;">{status_txt}</td>'
                                f'</tr>'
                            )

                    # --- Attendance mismatch rows ---
                    att_rows = ""
                    if len(att_df) > 0:
                        att_df = att_df.sort_values("Date")
                        for i, (_, r) in enumerate(att_df.iterrows()):
                            bg = "#ffffff" if i % 2 == 0 else "#fafbfd"
                            try:
                                plat = float(r["Platform_Hours"])
                            except Exception:
                                plat = 0.0
                            try:
                                att = float(r["Attendance_Hours"])
                            except Exception:
                                att = 0.0
                            try:
                                diff = float(r["Difference_Hours"])
                            except Exception:
                                diff = 0.0
                            try:
                                pct = float(r["Difference_Pct"])
                            except Exception:
                                pct = 0.0
                            att_rows += (
                                f'<tr>'
                                f'<td style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;color:#2a3a4a;">'
                                f'{pd.to_datetime(r["Date"]).strftime("%m/%d/%Y")}</td>'
                                f'<td align="right" style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;color:#2a3a4a;">{plat:.2f}</td>'
                                f'<td align="right" style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;color:#2a3a4a;">{att:.2f}</td>'
                                f'<td align="right" style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;font-weight:600;color:#c0392b;">{diff:.2f}</td>'
                                f'<td align="right" style="padding:7px 10px;border-bottom:1px solid #eef2f6;'
                                f'background-color:{bg};font-family:Segoe UI,Arial,sans-serif;'
                                f'font-size:12px;color:#2a3a4a;">{pct:.1f}%</td>'
                                f'</tr>'
                            )

                    comp_section = ""
                    if comp_rows:
                        comp_section = f"""
                        <div style="margin-top:10px;">
                            <div style="font-size:11px;font-weight:700;color:#012338;
                                text-transform:uppercase;letter-spacing:0.6px;
                                font-family:Segoe UI,Arial,sans-serif;margin-bottom:6px;">
                                Compliance Incidents
                            </div>
                            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                                style="width:100%;border-collapse:collapse;">
                                <tr>
                                    <th align="left" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Date</th>
                                    <th align="right" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Required</th>
                                    <th align="right" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Reported</th>
                                    <th align="right" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Missing</th>
                                    <th align="left" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Status</th>
                                </tr>
                                {comp_rows}
                            </table>
                        </div>
                        """

                    att_section = ""
                    if att_rows:
                        att_section = f"""
                        <div style="margin-top:10px;">
                            <div style="font-size:11px;font-weight:700;color:#012338;
                                text-transform:uppercase;letter-spacing:0.6px;
                                font-family:Segoe UI,Arial,sans-serif;margin-bottom:6px;">
                                Platform vs Attendance
                            </div>
                            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                                style="width:100%;border-collapse:collapse;">
                                <tr>
                                    <th align="left" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Date</th>
                                    <th align="right" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Platform</th>
                                    <th align="right" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Attendance</th>
                                    <th align="right" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Difference</th>
                                    <th align="right" style="background-color:#f0f4f8;color:#012338;
                                        font-family:Segoe UI,Arial,sans-serif;font-size:10px;font-weight:700;
                                        letter-spacing:0.5px;text-transform:uppercase;padding:6px 10px;">Diff %</th>
                                </tr>
                                {att_rows}
                            </table>
                        </div>
                        """

                    meta_parts = []
                    if company:
                        meta_parts.append(company)
                    if department:
                        meta_parts.append(department)
                    meta_str = " · ".join(meta_parts)

                    user_blocks_html += f"""
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                        style="width:100%;background-color:#ffffff;border:1px solid #e2e8f0;
                        border-radius:8px;margin-bottom:14px;">
                        <tr>
                            <td style="padding:14px 18px;">
                                <div style="font-family:Segoe UI,Arial,sans-serif;">
                                    <div style="font-size:14px;font-weight:700;color:#012338;">
                                        {user_name}
                                        <span style="font-weight:400;color:#6a7e9e;font-size:12px;">
                                            {f" · {meta_str}" if meta_str else ""}
                                        </span>
                                    </div>
                                    <div style="font-size:11px;color:#6a7e9e;margin-top:2px;">
                                        Source: {rec["Source"]} ·
                                        {len(comp_df)} compliance · {len(att_df)} attendance
                                    </div>
                                </div>
                                {comp_section}
                                {att_section}
                            </td>
                        </tr>
                    </table>
                    """

                summary_body = f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background-color:#ffffff;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
    style="width:100%;background-color:#ffffff;">
<tr><td style="padding:0;">

    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
        style="width:100%;background-color:#012338;">
        <tr>
            <td style="padding:26px 40px;font-family:Segoe UI,Arial,sans-serif;color:#ffffff;">
                <div style="font-size:22px;font-weight:700;color:#ffffff;">
                    ⏱️ TIME CONTROL PLATFORM · CONSOLIDATED SUMMARY
                </div>
                <div style="font-size:13px;opacity:0.85;margin-top:6px;color:#ffffff;">
                    All users · All incidents · Period {start_date} — {end_date}
                </div>
            </td>
        </tr>
    </table>

    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
        style="width:100%;background-color:#f8fafc;border-bottom:1px solid #e2e8f0;">
        <tr>
            <td style="padding:20px 40px;font-family:Segoe UI,Arial,sans-serif;">
                <p style="font-size:13px;color:#3f5a78;line-height:1.65;margin:0;">
                    This is a consolidated summary of all non-compliant and
                    attendance-mismatch incidents identified by the Time Control
                    Platform for the period under review. It is intended for the
                    QUALITY TEAM to review all users in a single view.
                </p>
            </td>
        </tr>
    </table>

    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
        style="width:100%;background-color:#ffffff;">
        <tr>
            <td style="padding:20px 40px 8px 40px;">
                {user_blocks_html if user_blocks_html else '<div style="font-family:Segoe UI,Arial,sans-serif;font-size:13px;color:#6a7e9e;">No incidents to report.</div>'}
            </td>
        </tr>
    </table>

    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
        style="width:100%;background-color:#012338;">
        <tr>
            <td style="padding:20px 40px;text-align:center;font-family:Segoe UI,Arial,sans-serif;
                color:#ffffff;">
                <div style="font-size:12px;opacity:0.9;">
                    Time Control Platform · Consolidated Summary · Generated automatically
                </div>
            </td>
        </tr>
    </table>

</td></tr>
</table>
</body>
</html>"""

                st.markdown("### Consolidated Summary Preview")
                st.text_input("TO", value=summary_recipient, disabled=True)
                st.text_area("CC", value="; ".join(summary_cc), height=60, disabled=True)
                st.text_input("SUBJECT", value=summary_subject, disabled=True)

                st.markdown("### Rendered Preview")
                st.components.v1.html(summary_body, height=900, scrolling=True)

                st.markdown("### Raw HTML")
                st.text_area("BODY (raw HTML)", value=summary_body, height=250)

                st.divider()

                if st.button("📧 Send Consolidated Summary to QUALITY TEAM"):

                    success, message = send_test_email(
                        recipient=summary_recipient,
                        subject=summary_subject,
                        body=summary_body,
                        cc_recipients=summary_cc,
                    )

                    if success:
                        st.success("✅ Consolidated summary sent to QUALITY TEAM.")
                    else:
                        st.error(f"❌ SMTP Error: {message}")


else:
    st.info("📌 Upload all files to begin.")
