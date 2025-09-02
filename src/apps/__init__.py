from apps.ai_extraction.models import (
    DocTypeModel,
    ExtractionAgentModel,
    ExtractionAuditModel,
    FallbackChainModel,
    FallbackStepModel,
    LLMCredentialModel,
    LLMModel,
    LLMProviderModel,
    PromptTemplateModel,
)
from apps.case.models import (
    Case,
    CaseClinicalStudyModel,
    CaseLiteratureModel,
    CaseNumberComponent,
    CaseNumberConfiguration,
    CaseReportInformationModel,
    CaseSequenceTracker,
    CaseStudyRegistrationModel,
    DuplicateSourceModel,
    LaboratoryModel,
    LinkReportModel,
    ReportDuplicateModel,
    ReportSourceModel,
    SenderCommentsModel,
    SenderDiagnosisModel,
)
from apps.case.models.reporter_info import ReporterInfoModel
from apps.clients.models.clients import Clients
from apps.company_product.models import (
    ActiveSubstance,
    CompanyProduct,
    CompanyProductActiveSubstanceLink,
)
from apps.document_intake.models.document_intake import DocumentIntakeHistory
from apps.mail_box_config.models import (
    MicrosoftCredentialsConfig,
    MicrosoftMailBoxConfig,
)
from apps.master_modules.models import LookupModel, LookupValuesModel
from apps.meddra.model import MeddraTermModel
from apps.media.models.media import Media
from apps.modules.models.modules import Modules
from apps.permissions.models.permissions import Permissions
from apps.roles.models.roles import Roles
from apps.system_audit_trial.models.system_audit_trial import (
    AuditFieldChange,
    AuditSession,
)
from apps.tenant.models import Tenant, TenantUsers
from apps.users.models.user import Users
from core.db import Base

__all__ = [
    "Base",
    "Users",
    "Roles",
    "Modules",
    "Permissions",
    "Clients",
    "LLMProviderModel",
    "LLMModel",
    "LLMCredentialModel",
    "DocTypeModel",
    "PromptTemplateModel",
    "FallbackChainModel",
    "FallbackStepModel",
    "ExtractionAuditModel",
    "ExtractionAgentModel",
    "DocumentIntakeHistory",
    "Tenant",
    "TenantUsers",
    "MicrosoftCredentialsConfig",
    "MicrosoftMailBoxConfig",
    "Media",
    "LookupModel",
    "LookupValuesModel",
    "Case",
    "CaseNumberConfiguration",
    "CaseNumberComponent",
    "CaseSequenceTracker",
    "AuditSession",
    "AuditFieldChange",
    "LinkReportModel",
    "DuplicateSourceModel",
    "SenderDiagnosisModel",
    "SenderCommentsModel",
    "ReportSourceModel",
    "ReportDuplicateModel",
    "CaseReportInformationModel",
    "MeddraTermModel",
    "CompanyProduct",
    "ActiveSubstance",
    "CompanyProductActiveSubstanceLink",
    "ReporterInfoModel",
    "CaseClinicalStudyModel",
    "CaseStudyRegistrationModel",
    "CaseLiteratureModel",
    "LaboratoryModel",
]
