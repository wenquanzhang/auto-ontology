// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { Button } from '@/common/Button';
import { Icon, IconName } from '@/common/icons';
import { PopoverMenu } from '@/common/PopoverMenu';
import { ButtonTheme, Size } from '@/enums/button';
import { useT } from '@/lib/i18n/provider';

/** The Edit / Delete menu of one analysis, on its card and on its table row. */
export const AnalysisActionsMenu = ({
	name,
	onEdit,
	onDelete,
}: {
	name: string;
	onEdit: () => void;
	onDelete: () => void;
}) => {
	const t = useT();
	return (
		<PopoverMenu
			// A flex box: as a block, the wrapper adds a line box that pushes the button up.
			className="flex shrink-0 items-center"
			items={[
				{
					label: t('Edit'),
					icon: <Icon name={IconName.Pencil} className="h-6 w-6" />,
					onClick: onEdit,
				},
				{
					label: t('Delete'),
					icon: <Icon name={IconName.Trash} className="h-6 w-6" />,
					onClick: onDelete,
					danger: true,
				},
			]}
			trigger={({ toggle }) => (
				<Button
					theme={ButtonTheme.IconNeutral}
					size={Size.SMALL}
					iconOnly
					type="button"
					onClick={toggle}
					aria-label={t('Actions for {name}', { name })}
				>
					<Icon name={IconName.DotsVertical} className="h-6 w-6" />
				</Button>
			)}
		/>
	);
};
