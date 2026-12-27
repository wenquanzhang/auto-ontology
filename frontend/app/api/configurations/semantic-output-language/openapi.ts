// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { z } from 'zod';
import { SEMANTIC_OUTPUT_LANGUAGES } from '@/lib/semanticLanguage';
import type { OpenApiRoute } from '@/types/openapi';

// Exported so route.ts enforces exactly what this spec advertises, rather than
// the two drifting apart.
export const semanticOutputLanguageBody = z.object({
	language: z
		.enum(SEMANTIC_OUTPUT_LANGUAGES)
		.describe('Language semantic layers are generated in.'),
});

const semanticOutputLanguageSchema = z.object({
	language: z
		.enum(SEMANTIC_OUTPUT_LANGUAGES)
		.describe('Language semantic layers are generated in.'),
});

export const openapi: OpenApiRoute = {
	get: {
		responses: {
			200: {
				description:
					'The language semantic layers are generated in. `en` when unset. ' +
					'Stored as `en` or `zh-CN`; `zh` and `zh-cn` aliases are read as `zh-CN`.',
				schema: semanticOutputLanguageSchema,
			},
		},
	},
	put: {
		body: {
			description: '`language` must be `en` or `zh-CN`.',
			schema: semanticOutputLanguageBody,
		},
		responses: {
			200: {
				description:
					'The stored language. Applies to semantic layers generated or recompiled from ' +
					'now on; existing or imported content is not translated.',
				schema: semanticOutputLanguageSchema,
			},
			400: { description: 'Body is not JSON, or `language` is not `en` or `zh-CN`.' },
		},
	},
};
