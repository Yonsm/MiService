import unittest
from unittest.mock import AsyncMock

from miservice import MiIOService
from miservice.miiocommand import miio_command


class DeviceSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_complete_non_numeric_did_takes_priority_over_prefix_and_name(
        self,
    ) -> None:
        """Prefer complete opaque DIDs for reads, writes and actions."""
        for did in ['lumi.example123', 'blt.example123', 'huami.example/123']:
            with self.subTest(did=did):
                service = MiIOService(None)
                service.device_list = AsyncMock(
                    return_value=[
                        {'did': did + '4', 'name': did},
                        {'did': did, 'name': 'Target sensor'},
                    ]
                )
                service.miio_get_props = AsyncMock(return_value=[True])
                service.miio_set_props = AsyncMock(return_value=[0])
                service.miot_action = AsyncMock(return_value=0)

                self.assertEqual(await miio_command(service, did, '2-1'), [True])
                self.assertEqual(await miio_command(service, did, '2-1=true'), [0])
                self.assertEqual(await miio_command(service, did, '2-1 []'), 0)

                self.assertEqual(service.miio_get_props.await_args.args[0], did)
                self.assertEqual(service.miio_set_props.await_args.args[0], did)
                self.assertEqual(service.miot_action.await_args.args[0], did)

    async def test_exact_device_name_takes_priority_over_keyword_matches(self) -> None:
        """Resolve an exact name before partial matches."""
        service = MiIOService(None)
        service.device_list = AsyncMock(
            return_value=[
                {'did': '123', 'name': 'Bedroom light secondary'},
                {'did': '456', 'name': 'Bedroom light'},
            ]
        )
        service.miio_get_props = AsyncMock(return_value=[True])

        await miio_command(service, 'Bedroom light', '2-1')

        self.assertEqual(service.miio_get_props.await_args.args[0], '456')

    async def test_ambiguous_selector_does_not_read_or_control_a_device(self) -> None:
        """Reject multiple matching device IDs before dispatch."""
        for names in [
            ('Bedroom light', 'Bedroom light'),
            ('Bedroom one', 'Bedroom two'),
        ]:
            with self.subTest(names=names):
                service = MiIOService(None)
                service.device_list = AsyncMock(
                    return_value=[
                        {'did': '123', 'name': names[0]},
                        {'did': '456', 'name': names[1]},
                    ]
                )
                service.miio_get_props = AsyncMock()
                service.miio_set_props = AsyncMock()
                selector = names[0] if names[0] == names[1] else 'Bedroom'
                for command in ['2-1', '2-1=true']:
                    with self.assertRaisesRegex(ValueError, 'Multiple devices match'):
                        await miio_command(service, selector, command)
                service.miio_get_props.assert_not_awaited()
                service.miio_set_props.assert_not_awaited()

    async def test_unique_keyword_match_remains_supported(self) -> None:
        """Keep a unique partial name usable as a selector."""
        service = MiIOService(None)
        service.device_list = AsyncMock(
            return_value=[{'did': '123', 'name': 'Bedroom light'}]
        )
        service.miio_get_props = AsyncMock(return_value=[True])

        await miio_command(service, 'Bedroom', '2-1')

        self.assertEqual(service.miio_get_props.await_args.args[0], '123')

    async def test_duplicate_records_for_one_did_are_unambiguous(self) -> None:
        """Treat repeated records for the same DID as one device."""
        service = MiIOService(None)
        service.device_list = AsyncMock(
            return_value=[
                {'did': 'lumi.example123', 'name': 'Sensor'},
                {'did': 'lumi.example123', 'name': 'Sensor alias'},
            ]
        )
        service.miio_get_props = AsyncMock(return_value=[True])

        await miio_command(service, 'lumi.example123', '2-1')

        self.assertEqual(service.miio_get_props.await_args.args[0], 'lumi.example123')

    async def test_numeric_did_keeps_direct_request_behavior(self) -> None:
        """Send numeric DIDs directly without a device-list request."""
        service = MiIOService(None)
        service.device_list = AsyncMock()
        service.miio_get_props = AsyncMock(return_value=[True])

        await miio_command(service, '123', '2-1')

        service.device_list.assert_not_awaited()
        self.assertEqual(service.miio_get_props.await_args.args[0], '123')

    async def test_missing_device_keeps_not_found_result(self) -> None:
        """Keep the existing result for a missing selector."""
        service = MiIOService(None)
        service.device_list = AsyncMock(return_value=[])
        service.miio_get_props = AsyncMock()

        result = await miio_command(service, 'Missing sensor', '2-1')

        self.assertEqual(result, 'Device not found: Missing sensor')
        service.miio_get_props.assert_not_awaited()


class DeviceListSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_non_numeric_did_resolves_through_device_list_filtering(self) -> None:
        """Resolve non-numeric DIDs through the actual list filtering."""
        service = MiIOService(None)
        service.miio_request = AsyncMock(
            return_value={
                'list': [
                    {
                        'did': 'lumi.example1234',
                        'name': 'Other sensor',
                        'model': 'sensor',
                        'token': 'test-token',
                    },
                    {
                        'did': 'lumi.example123',
                        'name': 'Target sensor',
                        'model': 'sensor',
                        'token': 'test-token',
                    },
                ]
            }
        )
        service.miio_get_props = AsyncMock(return_value=[True])

        self.assertEqual(await miio_command(service, 'lumi.example123', '2-1'), [True])

        self.assertEqual(service.miio_get_props.await_args.args[0], 'lumi.example123')
        self.assertEqual(
            (await service.device_list('Target sensor'))[0]['did'], 'lumi.example123'
        )


if __name__ == '__main__':
    unittest.main()
