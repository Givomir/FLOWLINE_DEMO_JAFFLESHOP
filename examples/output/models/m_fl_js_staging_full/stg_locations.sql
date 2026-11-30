-- Generated from mapping m_FL_JS_STAGING_FULL, target STG_LOCATIONS (instance STG_LOCATIONS). Do not edit by hand.
-- CONVERSION FAILED: this model cannot be converted faithfully; see conversion_report.md.
-- ERROR UN_REGIONS: Custom Transformation (pmuniontrans) transformation is not supported yet (Tier 3)
-- ERROR RTR_REGION: Router transformation is not supported yet (Tier 3)
-- depends_on: {{ source('raw', 'raw_stores') }}
{% if execute %}{{ exceptions.raise_compiler_error("converter: model stg_locations: UN_REGIONS: Custom Transformation (pmuniontrans) transformation is not supported yet (Tier 3) (and 1 more); see conversion_report.md") }}{% endif %}
select 1 as conversion_failed
