"""Émettre des données de démonstration agriculture, maison ou tracking."""

import argparse
from collections.abc import Callable
from contextlib import ExitStack
from getpass import getpass
from pathlib import Path
from tempfile import gettempdir
from time import monotonic, sleep
from uuid import UUID

from receive_commands import HttpCommands, SimulatedActuator
from scenarios import SCENARIOS, Scenario
from send_telemetry import MqttSender, message, send_http


def poll_actuator(receiver: HttpCommands, actuator: SimulatedActuator, device_id: UUID) -> None:
    for command in receiver.poll():
        if command.device_id != device_id:
            raise RuntimeError("Commande adressée à un autre équipement.")
        result = actuator.apply(command)
        if result is not None and receiver.acknowledge(command.command_id, result) != 202:
            raise RuntimeError("Le Gateway a refusé l’acquittement de la commande.")


def simulate(
    scenario: Scenario,
    send: Callable[[bytes], None],
    samples: int,
    interval: int,
    state: Callable[[], bool],
    poll: Callable[[], None] | None,
) -> None:
    for index in range(samples):
        if poll is not None:
            poll()
        send(message(scenario.sample(index, state())))
        print(f"Mesure simulée {index + 1}/{samples} acceptée par le transport.", flush=True)
        if index + 1 == samples:
            break
        deadline = monotonic() + interval
        while (remaining := deadline - monotonic()) > 0:
            sleep(min(2, remaining) if poll else remaining)
            if poll:
                poll()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=SCENARIOS)
    parser.add_argument("--identifier", required=True, help="Identifiant de connexion de la démo")
    parser.add_argument("--device-id", type=UUID, required=True)
    parser.add_argument("--samples", type=int, choices=range(1, 361), metavar="1…360", default=90)
    parser.add_argument("--interval", type=int, choices=range(1, 61), metavar="1…60", default=10)
    parser.add_argument("--http-url", default="http://127.0.0.1:18080")
    parser.add_argument("--mqtt-host", default="127.0.0.1")
    parser.add_argument("--mqtt-port", type=int, default=11883)
    args = parser.parse_args()
    secret = getpass("Secret de l’équipement de démonstration : ")
    scenario = SCENARIOS[args.scenario]

    def inactive() -> bool:
        return False

    try:
        with ExitStack() as stack:
            poll = None
            state = inactive
            if scenario.protocol == "mqtt":
                sender = stack.enter_context(
                    MqttSender(args.mqtt_host, args.mqtt_port, args.identifier, secret)
                )

                def send(payload: bytes) -> None:
                    status = sender.publish(args.device_id, payload)
                    if status.is_failure or status.value == 16:
                        raise RuntimeError(f"Mesure MQTT refusée ou sans abonné ({status}).")

            else:
                receiver = HttpCommands(args.http_url, args.identifier, secret)
                actuator = SimulatedActuator(
                    Path(gettempdir()) / f"weconnect-actuator-{args.device_id}.db"
                )
                stack.callback(actuator.close)
                state = actuator.enabled

                def poll() -> None:
                    poll_actuator(receiver, actuator, args.device_id)

                def send(payload: bytes) -> None:
                    status = send_http(args.http_url, args.identifier, secret, payload)
                    if status != 202:
                        raise RuntimeError(f"Mesure HTTP refusée ({status}).")

            simulate(scenario, send, args.samples, args.interval, state, poll)
    except KeyboardInterrupt:
        print("Simulation arrêtée.")
    except (RuntimeError, OSError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
