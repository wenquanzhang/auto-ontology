// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

/**
 * Values of the Semantic generation language setting (Settings > Management).
 *
 * The stored value is read by the ingestion service before compiling a semantic
 * layer. Kept free of Prisma and Next-runtime imports: the client settings
 * page, the route handler and the OpenAPI generator all import it.
 */

/**
 * Languages a semantic layer may be generated in. Stored as-is: `zh-CN` is the
 * semantic output language, not the UI locale `zh`.
 */
export const SEMANTIC_OUTPUT_LANGUAGES = ['en', 'zh-CN'] as const;

export type SemanticOutputLanguage = (typeof SEMANTIC_OUTPUT_LANGUAGES)[number];

export const DEFAULT_SEMANTIC_OUTPUT_LANGUAGE: SemanticOutputLanguage = 'en';

/** Endonyms: shown untranslated in the picker (English / 简体中文). */
export const SEMANTIC_LANGUAGE_LABELS: Record<SemanticOutputLanguage, string> = {
	en: 'English',
	'zh-CN': '简体中文',
};

/** Whether `value` is a language the PUT handler accepts. */
export function isSemanticOutputLanguage(value: unknown): value is SemanticOutputLanguage {
	return (
		typeof value === 'string' &&
		(SEMANTIC_OUTPUT_LANGUAGES as readonly string[]).includes(value)
	);
}

/**
 * Read the stored language the way the Python reader does: `zh` and `zh-cn`
 * aliases normalize to `zh-CN`, and a missing or unrecognized value means
 * English. The page and the API then never show a language the backend is not
 * actually compiling in.
 */
export function readSemanticOutputLanguage(
	value: string | null | undefined,
): SemanticOutputLanguage {
	const normalized = value?.trim().toLowerCase() ?? '';
	if (normalized === 'zh' || normalized === 'zh-cn') return 'zh-CN';
	if (normalized === 'en') return 'en';
	return DEFAULT_SEMANTIC_OUTPUT_LANGUAGE;
}
