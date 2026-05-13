function get_last_serial_from_fqid(fqid) {
    serial = fqid.split("/").at(-1)
    return serial;
}

window.get_last_serial_from_fqid = get_last_serial_from_fqid;