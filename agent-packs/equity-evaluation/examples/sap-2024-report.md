# Equity Research Report

## Identity
Ticker: SAP

## Metrics
{
  "ticker": "SAP",
  "years": [
    2015,
    2016,
    2017,
    2018,
    2019,
    2020,
    2021,
    2022,
    2023,
    2024
  ],
  "revenue_cagr_10y": 8.477675538091622,
  "ebit_cagr_10y": 9.305367514778219,
  "net_debt_to_ebit": 0.5306122448979592,
  "has_negative_ebit_year": false,
  "max_ebit_drawdown": 0,
  "roe": 19.842105263157897,
  "roce": 22.685185185185187,
  "fcf_latest": 40.5,
  "eps_latest": 2.1,
  "shares_latest": 120,
  "warnings": []
}

## AAQS
{
  "schema_version": 1,
  "ticker": "SAP",
  "criteria": [
    {
      "id": "revenue-cagr-10y",
      "label": "Revenue CAGR 10y",
      "status": "pass",
      "actual_value": 8.477675538091622,
      "threshold": 5,
      "inputs_used": [
        "revenue_cagr_10y"
      ],
      "confidence_floor": "derived"
    },
    {
      "id": "revenue-cagr-next-3y",
      "label": "Revenue CAGR next 3y est",
      "status": "pass",
      "actual_value": 8.285103854658416,
      "threshold": 5,
      "inputs_used": [
        "revenue_cagr_next_3y"
      ],
      "confidence_floor": "estimated"
    },
    {
      "id": "ebit-cagr-10y",
      "label": "EBIT CAGR 10y",
      "status": "pass",
      "actual_value": 9.305367514778219,
      "threshold": 5,
      "inputs_used": [
        "ebit_cagr_10y"
      ],
      "confidence_floor": "derived"
    },
    {
      "id": "ebit-cagr-next-3y",
      "label": "EBIT CAGR next 3y est",
      "status": "pass",
      "actual_value": 14.174052593898434,
      "threshold": 5,
      "inputs_used": [
        "ebit_cagr_next_3y"
      ],
      "confidence_floor": "estimated"
    },
    {
      "id": "net-debt-to-ebit",
      "label": "Net financial debt",
      "status": "pass",
      "actual_value": 0.5306122448979592,
      "threshold": 4,
      "inputs_used": [
        "net_debt_to_ebit"
      ],
      "confidence_floor": "derived"
    },
    {
      "id": "no-negative-ebit",
      "label": "No negative EBIT year",
      "status": "pass",
      "actual_value": false,
      "threshold": false,
      "inputs_used": [
        "has_negative_ebit_year"
      ],
      "confidence_floor": "derived"
    },
    {
      "id": "ebit-drawdown",
      "label": "EBIT drawdown",
      "status": "pass",
      "actual_value": 0,
      "threshold": 50,
      "inputs_used": [
        "max_ebit_drawdown"
      ],
      "confidence_floor": "derived"
    },
    {
      "id": "roe",
      "label": "ROE",
      "status": "pass",
      "actual_value": 19.842105263157897,
      "threshold": 15,
      "inputs_used": [
        "roe"
      ],
      "confidence_floor": "derived"
    },
    {
      "id": "roce",
      "label": "ROCE",
      "status": "pass",
      "actual_value": 22.685185185185187,
      "threshold": 15,
      "inputs_used": [
        "roce"
      ],
      "confidence_floor": "derived"
    },
    {
      "id": "expected-return",
      "label": "Expected annual return",
      "status": "fail",
      "actual_value": 0.8785784496233351,
      "threshold": 10,
      "inputs_used": [
        "expected_annual_return"
      ],
      "confidence_floor": "estimated"
    }
  ],
  "score": 9,
  "timestamp": null
}

## Valuation
{
  "ticker": "SAP",
  "dcf_fair_value": 56.0306371517549,
  "fmv_fair_value": 52.5,
  "multiple_fair_values": [
    56.7,
    48.300000000000004
  ],
  "fair_value_range": {
    "low": 48.300000000000004,
    "high": 56.7
  },
  "expected_annual_return": 0.8785784496233351,
  "convergence": true,
  "convergence_tolerance": 0.2
}

## Analyst sections
Analyst prose files were not supplied.

## Verdict
See AAQS and valuation outputs.

Disclosure: This is an automated research workflow for informational purposes only, not investment advice. Verify all data independently; outputs may contain errors and are not a recommendation.