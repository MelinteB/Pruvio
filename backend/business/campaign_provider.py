"""OpenAI Responses adapter for merchant-reviewed draft copy."""
import json
import logging
import os
from http.client import IncompleteRead
from urllib.error import HTTPError
from urllib.request import Request

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)

class GeneratedDraft(BaseModel):
    model_config={'str_strip_whitespace':True,'extra':'forbid'}
    headline:str=Field(min_length=5,max_length=100)
    message:str=Field(min_length=10,max_length=500)
    cta:str=Field(min_length=3,max_length=42)
    alt_text:str=Field(min_length=5,max_length=160)
    visual_brief:str=Field(min_length=12,max_length=300)
    motion_storyboard:str=Field(min_length=5,max_length=400)
    watermark_text:str=Field(max_length=70)


def parse_generated_draft(provider_response:dict,creative_format:str,requested_watermark:str)->GeneratedDraft:
    """Validate provider text without logging merchant, customer or generated copy."""
    if not isinstance(provider_response,dict):
        raise ValueError('Malformed response')
    status=provider_response.get('status')
    details=provider_response.get('incomplete_details') or {}
    if isinstance(details,dict) and details.get('reason')=='content_filter':
        raise HTTPException(422,'Please revise the campaign brief.')
    if status=='failed' or provider_response.get('error'):
        error=provider_response.get('error')
        if isinstance(error,dict) and error.get('code') in ('server_error','rate_limit_exceeded','model_not_found'):
            raise ValueError('Temporary provider error')
        raise HTTPException(502,'Campaign provider rejected this request.')
    segments=[]
    output=provider_response.get('output')
    if not isinstance(output,list):
        raise ValueError('Missing output')
    for item in output:
        if not isinstance(item,dict) or not isinstance(item.get('content',[]),list):
            raise ValueError('Invalid output')
        for part in item.get('content',[]):
            if not isinstance(part,dict):
                raise ValueError('Invalid content')
            if part.get('type')=='refusal':
                raise HTTPException(422,'Please revise the campaign brief.')
            if part.get('type')=='output_text' and isinstance(part.get('text'),str):
                segments.append(part['text'])
    if status not in (None,'completed') or not segments:
        raise ValueError('Incomplete provider response')
    try:
        content=json.loads(''.join(segments))
        if isinstance(content,dict):
            # The merchant controls the watermark; generated changes are ignored.
            content['watermark_text']=requested_watermark
            # A still image has no motion. A short/empty storyboard is not an error here.
            motion=content.get('motion_storyboard')
            if creative_format=='image' and (not isinstance(motion,str) or not motion.strip()):
                content['motion_storyboard']='Static image; no animation.'
        draft=GeneratedDraft.model_validate(content)
        from .campaign_copy_v0624 import validate_campaign_copy
        validate_campaign_copy(draft.headline,draft.message)
        validate_campaign_copy(draft.cta,draft.alt_text)
        return draft
    except (ValueError,TypeError) as exc:
        if isinstance(exc,ValidationError):
            issues=[e['type'] for e in exc.errors()]
        else:
            issues=[{'field':'response_json','type':type(exc).__name__}]
        logger.warning('AI campaign response validation failed: %s',issues)
        raise ValueError('AI campaign format mismatch') from None


def generate_copy(body,secret,creative_format,watermark,open_request,timeout):
    """Retry once with the same facts, image bytes, schema and safety instructions."""
    backup=os.getenv('PRUVS_CAMPAIGN_AI_FALLBACK_MODEL','gpt-4.1-mini').strip()
    models=[body['model']]+([backup] if backup else [])
    for attempt,model in enumerate(models):
        request_body=dict(body,model=model)
        if attempt:
            request_body['instructions']+=' Check all field lengths and omit numeric loyalty terms from copy.'
        req=Request('https://api.openai.com/v1/responses',method='POST',
                    data=json.dumps(request_body).encode(),
                    headers={'Authorization':'Bearer '+secret,'Content-Type':'application/json'})
        try:
            with open_request(req,timeout=timeout) as response:
                raw=response.read(100_001)
            if len(raw)>100_000:
                raise ValueError('Response too large')
            draft=parse_generated_draft(json.loads(raw),creative_format,watermark)
            return draft,bool(attempt)
        except HTTPError as exc:
            with exc:
                try:
                    code=json.loads(exc.read(8192)).get('error',{}).get('code')
                except (ValueError,AttributeError,OSError,IncompleteRead):
                    code=None
            retryable=exc.code in (408,429,500,502,503,504) or (
                exc.code in (400,404) and code=='model_not_found')
            if not retryable or code in ('insufficient_quota','billing_hard_limit_reached','content_policy_violation'):
                raise HTTPException(502,'Check campaign provider access or revise the brief.') from None
            logger.warning('Campaign provider status=%s attempt=%s',exc.code,attempt+1)
        except (OSError,IncompleteRead,ValueError,RecursionError):
            logger.warning('Campaign transport or output failure attempt=%s',attempt+1)
    raise HTTPException(502,'AI draft unavailable. Edit the headline and message manually or try again later.')
