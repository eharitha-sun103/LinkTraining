import csv
import os
import platform
import re
import subprocess
import sys
import threading
import time
import datetime
import serial


test_link = "fpga"
test_port = "A"
test_cdr_setting = 2
bist_duration_ms = 100000
poll_duration_ms = 10
link_ready_max_retry = 1
bist_repeat_times = 1

#eq_values = [0xB4, 0xB8, 0xBC, 0xBD, 0xBE, 0xBF, 0xA4, 0xA8, 0xAC, 0xAD, 0xAE, 0xAF]
eq_values = [0xB4, 0xB8, 0xBC, 0xBD, 0xBE, 0xBF, 0xA4, 0xA8, 0xAC, 0xAD, 0xAE, 0xAF, 0x84, 0x88, 0x8C, 0x8D, 0x8E, 0x8F, 0x94, 0x98, 0x9C, 0x9D, 0x9E, 0x9F]
#eq_values=[0xBC, 0xB4]

pe_values = [
    #[0x00, 0x80],
    #[0x00, 0xfe],
    #[0x00, 0xfd],
    #[0x00, 0xfc],
    #[0x00, 0xf7],
    #[0x00, 0xf6],
    #[0x00, 0xf5],
    #[0x00, 0xf4],
    #[0x00, 0xef],
    #[0x00, 0xee],
    #[0x00, 0xed],
    #[0x00, 0xec],
    #[0x00, 0xe7],
    #[0x00, 0xe6],
    #[0x00, 0xe5],
    #[0x00, 0xe4],
    #[0x00, 0xe3],
    #[0x00, 0xe3],
    [0x01, 0x80],
    #[0x01, 0xff],
    #[0x01, 0xe3],
    #[0x01, 0x80],
    #[0x02, 0xff],
    #[0x02, 0xe3],
    #[0x02, 0x80],
    #[0x03, 0xff],
    #[0x03, 0xe3],
    #[0x03, 0x80],
]

data_rate_values = [2500]

errors_threshold = 20

csv_file_name = f"p1p1_{test_link}_{test_port}_bist_{time.time()}_B0.csv"
nrf_console = None

nrf_path = "/mnt/vendor/syncboss/data"
nrf_algo_file = "hsfpga_algo.sea"
nrf_data_file = "hsfpga_data.sed"
soc_path = "/data/local/tmp"
rtl_prefix_path = "HMD_HS_FPGA_"
rtl_name = "parallel2mipi_NX_impl_1_"
rtl_folder_new_ip = "tpg_new_dphy_tx_ip"
rtl_folder_old_ip = "mipi_timing_to_meta_min_blank_bit_file_sspi"


def update_nrf_rtl(nrf_console, data_rate):
    rtl_algo_path = (
        # f"{soc_path}/{rtl_prefix_path}{data_rate}_TPG/{rtl_name}{data_rate}m_algo.sea" # old ip
        f"{soc_path}/{data_rate}Mbps/{rtl_name}{data_rate}m_algo.sea"  # new ip
    )
    rtl_data_path = (
        # f"{soc_path}/{rtl_prefix_path}{data_rate}_TPG/{rtl_name}{data_rate}m_data.sed" # old ip
        f"{soc_path}/{data_rate}Mbps/{rtl_name}{data_rate}m_data.sed"  # new ip
    )
    nrf_algo_path = f"{nrf_path}/{nrf_algo_file}"
    nrf_data_path = f"{nrf_path}/{nrf_data_file}"

    adb('adb shell "setprop vendor.syncbosshal.mnt.ready 1"')
    time.sleep(1)
    print(adb('adb shell "mount | grep -i syncboss"'))
    print(f"copying FPGA RTL of {data_rate}Mbps")
    adb(f'adb shell "cp {rtl_algo_path} {nrf_algo_path}"')
    adb(f'adb shell "cp {rtl_data_path} {nrf_data_path}"')
    adb('adb shell "setprop vendor.syncbosshal.mnt.ready 0"')
    print(f"flashing FPGA RTL")
    nrf_console.flash_hs_fpga()


def setup_rtl_environment():
    adb(f"adb push {rtl_folder_new_ip}/* {soc_path}/")
    adb(f"adb push {rtl_folder_old_ip}/* {soc_path}/")


class nrf_serdes:
    def __init__(self, i2cbus):
        self.i2cbus = i2cbus
        self.tty = "/dev/ttyACM0"

    def reset_serializer(self):
        adb(f'adb shell "echo "gpio conf pcal6534_bank0@0 14 o" > {self.tty}"')
        time.sleep(0.5)
        adb(f'adb shell "echo "gpio set pcal6534_bank0@0 14 1" > {self.tty}"')
        time.sleep(0.5)
        adb(f'adb shell "echo "gpio set pcal6534_bank0@0 14 0" > {self.tty}"')
        time.sleep(0.5)
        adb(f'adb shell "echo "gpio conf tcal6416-1@21 5 o" > {self.tty}"')
        time.sleep(0.5)
        adb(f'adb shell "echo "gpio set tcal6416-1@21 5 1" > {self.tty}"')
        time.sleep(0.5)
        adb(f'adb shell "echo "gpio set tcal6416-1@21 5 0" > {self.tty}"')
        time.sleep(0.5)

    def i2cwrite(self, command):
        i2c_command = f"i2c write {self.i2cbus} {command}"
        # print(i2c_command)

        adb(f'adb shell "echo "{i2c_command}" > {self.tty}"')
        time.sleep(0.6)

    def flash_hs_fpga(self):
        adb(f'adb shell "echo "oc flash_hs_fpga" > {self.tty}"')
        time.sleep(5)

def write_to_csv1(
    file_name,
    data_rate,
    pe_value,
    eq_value,
    duration,
    error_flag0,
    error_counts0,
    error_flag1,
    error_counts1,
    error_flag2,
    error_counts2,
    error_flag3,
    error_counts3,
    error_countsave,
):
    with open(file_name, "a", newline="") as file:
        writer = csv.writer(file)
        pe_value_int = int(pe_value, 16) if isinstance(pe_value, str) else pe_value
        eq_value_int = int(eq_value, 16) if isinstance(eq_value, str) else eq_value
        print(
            f"{test_link}, {test_port}, {pe_value}, {eq_value}, {data_rate}, {duration}, {error_flag0}, {error_counts0}, {error_flag1}, {error_counts1}, {error_flag2}, {error_counts2}, {error_flag3}, {error_counts3}, {error_countsave}"
         #    f"{test_link}, {test_port}, {pe_value}, {eq_value}, {data_rate}, {duration}, {error_flag0}, {error_counts0}"
        )
        writer.writerow(
            [
                test_link,
                test_port,
                pe_value,
                eq_value,
                data_rate,
                duration,
                error_flag0,
                error_counts0,
                error_flag1,
                error_counts1,
                error_flag2,
                error_counts2,
                error_flag3,
                error_counts3,
                error_countsave,
            ]
        )

# def write_to_csv2(
#     file
#         )
#         pe0, pe1 = pe_value if isinstance(pe_value, list) else (pe_value, None)
#         writer.writerow([
#             test_link,
#             test_port,
#             pe0,
#             pe1,
#             eq_value,
#             data_rate,
#             duration,
#             error_flag0,
#             error_counts0,
#             error_flag1,
#             error_counts1,
#             error_flag2,
#             error_counts2,
#             error_flag3,
#             error_counts3,
#             error_countsave,
#         ])


def adb(adb_cmd):
    """
    execute adb command
    :param adb_cmd: adb command to execute
    :return return adb execute output when succeeds, otherwise return errorcnt
    """
    try:
        result = subprocess.run(adb_cmd, shell=True, capture_output=True, text=True)
        # print(adb_cmd)
        # print(result.stdout.strip())
        if result.returncode == 0:
            return result.stdout.strip()
        else:
            return f"adb execution error: {result.stderr.strip()}"
    except Exception as e:
        return f"adb execution exception: {str(e)}"

def check_link_ready():
    if test_link == "fpga":
        text = adb('adb shell "i2ctransfer -f -y 7 w1@0x2e 0x62 r2"')
    elif test_link == "rgb" and test_port == "A":
        text = adb('adb shell "i2ctransfer -f -y 15 w1@0x3e 0x62 r2"')
    elif test_link == "rgb" and test_port == "B":
        text = adb('adb shell "i2ctransfer -f -y 15 w1@0x3e 0x63 r2"')

    hex_bytes = re.findall(r"0x[0-9a-fA-F]+", text)
    if len(hex_bytes) >= 2:
        target_byte = int(hex_bytes[-1], 16)
        if target_byte != 0x03:
            # print("Error: link ready is down, pls reset TX")
            return False
        else:
            return True
    else:
        print("Error reading link_ready status register")
    return False

def reset_bist(cdr):
    print(f"reset bist with cdr: {cdr}")
    # Configure TX & RX
    if test_link == "fpga":
        #reset pad conf reg for TX and RX. Changed it from 0xDA to 0x88 and 0x08 to 0x00
        nrf_console.i2cwrite("0x90 0x9A 0x08 0x00")
        # this sleep time will go away in actual OS code
        time.sleep(0.1)
        adb('adb shell "i2ctransfer -f -y 7 w4@0x2e 0x90 0x9A 0x00 0x00"')

        # optimize the performance for B0 in RX
        # CDR 1.0
        adb(
            'adb shell "i2ctransfer -f -y 7 w9@0x2e 0x60 0x00 0x00 0x82 0x28 0x00 0x00 0x03 0x30"'
        )
        # CDR 2.0
        if cdr == 2:
            adb(
                'adb shell "i2ctransfer -f -y 7 w9@0x2e 0x60 0x00 0x00 0x82 0x3C 0x00 0x00 0x03 0x10"'
            )
        # pll change to be confirmed if syntax is right
        nrf_console.i2cwrite("0x20 0x00 0x00 0x00 0x10 0x00 0x00")
        adb('adb shell "echo "i2c write i2c131 0x60 0x02 0x8A" > /tty/ACM0"')
        print(adb('adb shell "echo "i2c read i2c131 0x60 0x02 1" > /tty/ACM0"'))
        # activate BIST, port A
        #nrf_console.i2cwrite("0x40 0x18 0x00 0x00 0x00")

    elif test_link == "rgb" and test_port == "A":
        #reset pad conf reg for TX and RX
        nrf_console.i2cwrite("0x90 0xBF 0x08 0x00")
        time.sleep(0.1)
        adb('adb shell "i2ctransfer -f -y 15 w4@0x3e 0x90 0xBF 0x00 0x00"')

        # optimize the performance for B0 in RX
        # CDR 1.0
        adb(
            'adb shell "i2ctransfer -f -y 15 w9@0x3e 0x60 0x00 0x00 0x82 0x28 0x00 0x00 0x03 0x30"'
        )
        # CDR 2.0
        if cdr == 2:
            adb(
                'adb shell "i2ctransfer -f -y 15 w9@0x3e 0x60 0x00 0x00 0x82 0x3C 0x00 0x00 0x03 0x30"'
            )

        # activate BIST, port A
        #nrf_console.i2cwrite("0x40 0x18 0x00 0x00 0x00")

    elif test_link == "rgb" and test_port == "B":
        #reset pad conf reg for TX and RX
        nrf_console.i2cwrite("0x90 0xBF 0x08 0x00")
        time.sleep(0.1)
        adb('adb shell "i2ctransfer -f -y 15 w4@0x3e 0x90 0xBF 0x00 0x00"')

        # optimize the performance for B0 in RX
        # CDR 1.0
        adb(
            'adb shell "i2ctransfer -f -y 15 w9@0x3e 0x61 0x00 0x00 0x82 0x28 0x00 0x00 0x03 0x30"'
        )
        # CDR 2.0
        if cdr == 2:
            adb(
                'adb shell "i2ctransfer -f -y 15 w9@0x3e 0x61 0x00 0x00 0x82 0x3C 0x00 0x00 0x03 0x30"'
            )

        # activate BIST, port A
        #nrf_console.i2cwrite("0x40 0x58 0x00 0x00 0x00")

    time.sleep(0.1)

def reset_tx():
    # Reset the TX, disable/enable the MIPI DPHY clock
    if test_link == "fpga":
        #Deactivate the serializer
        nrf_console.i2cwrite("0x02 0x10 0x00 0x00 0x00")
        time.sleep(0.1)
        #Reactivate the serializer
        nrf_console.i2cwrite("0x02 0x00 0x00 0x00 0x00")
        time.sleep(0.1)

    elif test_link == "rgb" and test_port == "A":
        #Deactivate the serializer
        nrf_console.i2cwrite("0x02 0x10 0x00 0x00 0x00")
        time.sleep(0.1)
        #Reactivate the serializer
        nrf_console.i2cwrite("0x02 0x00 0x00 0x00 0x00")
        time.sleep(0.1)

    elif test_link == "rgb" and test_port == "B":
        #Deactivate the serializer
        nrf_console.i2cwrite("0x02 0x01 0x00 0x00 0x00")
        time.sleep(0.1)
        #Reactivate the serializer
        nrf_console.i2cwrite("0x02 0x00 0x00 0x00 0x00")
        time.sleep(0.1)

    time.sleep(0.1)

def reset_rx_error_counters():
    # Clean-up RX BIST counter registers (0x48)
    # Error counter is connected to lane 0
    if test_link == "fpga":
        adb('adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x04 0x00 0x00 0x00"')
        adb('adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x05 0x00 0x00 0x00"')
    elif test_link == "rgb" and test_port == "A":
        adb('adb shell "i2ctransfer -f -y 15 w5@0x3e 0x40 0x04 0x00 0x00 0x00"')
        adb('adb shell "i2ctransfer -f -y 15 w5@0x3e 0x40 0x05 0x00 0x00 0x00"')
    elif test_link == "rgb" and test_port == "B":
        adb('adb shell "i2ctransfer -f -y 15 w5@0x3e 0x40 0x44 0x00 0x00 0x00"')
        adb('adb shell "i2ctransfer -f -y 15 w5@0x3e 0x40 0x45 0x00 0x00 0x00"')

def poll_lane(adb_r_cmd, adb_w_cmds, flag_mask, poll_duration_ms, bist_duration_ms):
    """
    Polls the error register every poll_duration_ms, resets after each poll (using all cmds in adb_w_cmds),
    prints the register value, and tracks how often the error flag is high.
    Returns the average flag high ratio for the lane and total error count.
    """
    poll_count = 0
    flag_high_sum = 0
    error_counts = 0
    start_time = time.time()
    end_time = start_time + (bist_duration_ms / 1000.0)
    while time.time() < end_time:
        # Read register
        text = adb(adb_r_cmd)
        #print(f"Raw register read: {text}")  # Debug print
        hex_bytes = re.findall(r"0x[0-9a-fA-F]+", text)
        if len(hex_bytes) < 2:
            print("Malformed register read, skipping...")
            time.sleep(poll_duration_ms / 1000.0)
            continue
        error_flags = int(hex_bytes[-2], 16)
        error_count_lane = int(hex_bytes[-1], 16)
        error_counts += error_count_lane
        # Mask and count flag high
        flag_high = 1 if (error_flags & flag_mask) else 0
        flag_high_sum += flag_high
        poll_count += 1
        # Reset after poll (do all reset commands)
        for reset_cmd in adb_w_cmds:
            adb(reset_cmd)
        time.sleep(poll_duration_ms / 1000.0)
    avg_flag_high = flag_high_sum / poll_count if poll_count > 0 else 0
    return avg_flag_high, error_counts
def get_bist_result(pe, eq, data_rate, bist_duration_ms, poll_duration_ms, csv_file_name):
    activate_with_random_pattern()
    reset_rx_error_counters()
    # Lane configs: (desc, read_cmd, [reset_cmds], flag_mask)
    lane_configs = [
        ("Lane 0",
         'adb shell "i2ctransfer -f -y 7 w1@0x2e 0x48 r4"',
         [
             'adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x04 0x00 0x00 0x00"',
             'adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x05 0x00 0x00 0x00"'
         ],
         0x01),
        ("Lane 1",
         'adb shell "i2ctransfer -f -y 7 w1@0x2e 0x48 r4"',
         [
             'adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x04 0x00 0x20 0x00"',
             'adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x05 0x00 0x20 0x00"'
         ],
         0x02),
        ("Lane 2",
         'adb shell "i2ctransfer -f -y 7 w1@0x2e 0x48 r4"',
         [
             'adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x04 0x00 0x40 0x00"',
             'adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x05 0x00 0x40 0x00"'
         ],
         0x04),
        ("Lane 3",
         'adb shell "i2ctransfer -f -y 7 w1@0x2e 0x48 r4"',
         [
             'adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x04 0x00 0x60 0x00"',
             'adb shell "i2ctransfer -f -y 7 w5@0x2e 0x40 0x05 0x00 0x60 0x00"'
         ],
         0x08),
    ]
    avg_flag_highs = []
    error_counts = []
    for desc, r_cmd, w_cmds, flag_mask in lane_configs:
        print(f"--- Polling {desc} ---")
        avg_flag_high, error_count = poll_lane(
            r_cmd, w_cmds, flag_mask, poll_duration_ms, bist_duration_ms
        )
        avg_flag_highs.append(avg_flag_high)
        error_counts.append(error_count)
        print(f"{desc}: Average flag high = {avg_flag_high:.4f}, Total error count = {error_count}")
    # Save results
    error_countsave = sum(error_counts) / 4
    avg_flag_high_save = sum(avg_flag_highs) / 4
    print(f"Average error count across lanes: {error_countsave}")
    print(f"Average flag high across lanes: {avg_flag_high_save:.4f}")
    write_to_csv1(
        csv_file_name, data_rate, pe, eq, bist_duration_ms,
        avg_flag_highs[0], error_counts[0],
        avg_flag_highs[1], error_counts[1],
        avg_flag_highs[2], error_counts[2],
        avg_flag_highs[3], error_counts[3],
        error_countsave
    )

def activate_with_random_pattern():
    # Activate BIST with PRBS random pattern generation
    if test_link == "fpga":
        # activate BIST, port A
        nrf_console.i2cwrite("0x40 0x10 0x00 0x00 0x00")
    elif test_link == "rgb" and test_port == "A":
        # activate BIST, port A
        nrf_console.i2cwrite("0x40 0x18 0x00 0x00 0x00")
    elif test_link == "rgb" and test_port == "B":
        # activate BIST, port B
        nrf_console.i2cwrite("0x40 0x58 0x00 0x00 0x00")

    time.sleep(0.1)

def active_with_constant_pattern():
    # Activate BIST with PRBS constant pattern generation
    if test_link == "fpga":
        # activate BIST, port A
        nrf_console.i2cwrite("0x40 0x10 0x00 0x18 0x00")
    elif test_link == "rgb" and test_port == "A":
        # activate BIST, port A
        nrf_console.i2cwrite("0x40 0x10 0x00 0x18 0x00")
    elif test_link == "rgb" and test_port == "B":
        # activate BIST, port B
        nrf_console.i2cwrite("0x40 0x50 0x00 0x18 0x00")

    time.sleep(0.1)

def set_pe_eq(pe0, pe1, eq):
    if test_link == "fpga":
        nrf_console.i2cwrite(f"0x24 0x{pe0:02X} 0x{pe1:02X}")
        adb(f'adb shell "i2ctransfer -f -y 7 w3@0x2e 0x70 0x00 0x{eq:02X}"')
    elif test_link == "rgb" and test_port == "A":
        nrf_console.i2cwrite(f"0x24 0x{pe0:02X} 0x{pe1:02X}")
        adb(f'adb shell "i2ctransfer -f -y 15 w3@0x3e 0x70 0x00 0x{eq:02X}"')
    elif test_link == "rgb" and test_port == "B":
        nrf_console.i2cwrite(f"0x25 0x{pe0:02X} 0x{pe1:02X}")
        adb(f'adb shell "i2ctransfer -f -y 15 w3@0x3e 0x71 0x00 0x{eq:02X}"')

def start_bist(data_rate, pe0, pe1, eq):
    print(f"data_rate: {data_rate} pe0: 0x{pe0:02X} pe1: 0x{pe1:02X} eq: 0x{eq:02X}")
    reset_bist(test_cdr_setting)
    set_pe_eq(pe0, pe1, eq)
    active_with_constant_pattern()
    #wait for 1ms for the CDR frequency lock loop to lock
    time.sleep(0.001)

    for i in range(link_ready_max_retry):

        reset_tx()

        if not check_link_ready():
            print('Link not ready, retry...')
        else:
            break


    if not check_link_ready():
        print('Link not ready after max retries')
        return
    for i in range(bist_repeat_times):



        # NOTICE: since we wait for 0.1s after sending bist activation request to nrf
        #         the bist may be already started after we return from sleep
        #         if this is a concern, we can reset the rx error counters before sleep
        #time.sleep(bist_duration_ms / 1000)
        print(f"bist_duration: {bist_duration_ms}ms")


        get_bist_result([pe0, pe1], eq, data_rate, bist_duration_ms, poll_duration_ms, csv_file_name)

def bist_scan(data_rate):
    for pe in pe_values:
        for eq in eq_values:
            start_bist(data_rate, pe[0], pe[1], eq)

def main():
    adb("adb wait-for-device root")

    try:
        global nrf_console
        if test_link == "fpga":
            nrf_console = nrf_serdes("i2c132 0x2F")
            setup_rtl_environment()
        elif test_link == "rgb":
            nrf_console = nrf_serdes("i2c132 0x2B")

        for data_rate in data_rate_values:
            if test_link == "fpga":
                nrf_console.reset_serializer()
                update_nrf_rtl(nrf_console, data_rate)

            bist_scan(data_rate)

    except KeyboardInterrupt:
        print("Going to reset serdes")
    finally:
        print("exiting")
        set_pe_eq(0, 0, 0)
        reset_bist(test_cdr_setting)
        nrf_console.reset_serializer()


if __name__ == "__main__":
    main()
