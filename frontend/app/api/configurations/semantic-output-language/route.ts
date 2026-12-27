// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { NextResponse } from 'next/server';
import { getPrisma } from '@/lib/prisma';
import { SEMANTIC_OUTPUT_LANGUAGE_KEY } from '@/lib/configurations';
import { readSemanticOutputLanguage } from '@/lib/semanticLanguage';
import { withPermission } from '@/auth/with-auth';
import { semanticOutputLanguageBody } from './openapi';

// Key/value stored in the `configurations` table. The ingestion service reads
// this same key before compiling a semantic layer; an absent row means `en`.
// The value is the semantic output language (`en` or `zh-CN`), not the UI
// locale (`zh`).

// Report the instance-wide semantic generation language.
export const GET = withPermission({ visualization: ['read'] })(async () => {
	const row = await getPrisma().configuration.findUnique({
		where: { key: SEMANTIC_OUTPUT_LANGUAGE_KEY },
	});
	return NextResponse.json({ language: readSemanticOutputLanguage(row?.value) });
});

// Set the instance-wide semantic generation language (admin-only).
//
// Rejects anything but the two supported values rather than coercing it: the
// backend treats an unusable stored value as `en`, so a coerced value would be
// silently ignored while the page showed it as saved.
export const PUT = withPermission({ visualization: ['manage'] })(async (req) => {
	let raw: unknown;
	try {
		raw = await req.json();
	} catch {
		return NextResponse.json({ error: 'Body must be JSON.' }, { status: 400 });
	}

	const parsed = semanticOutputLanguageBody.safeParse(raw);
	if (!parsed.success) {
		return NextResponse.json({ error: 'Language must be "en" or "zh-CN".' }, { status: 400 });
	}

	const { language } = parsed.data;

	await getPrisma().configuration.upsert({
		where: { key: SEMANTIC_OUTPUT_LANGUAGE_KEY },
		create: { key: SEMANTIC_OUTPUT_LANGUAGE_KEY, value: language },
		update: { value: language },
	});

	return NextResponse.json({ language });
});
