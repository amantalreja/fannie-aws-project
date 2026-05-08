export const DEFAULT_SAMPLE_CSV_FILE_NAME = "sample_property_tape.csv";

export const DEFAULT_SAMPLE_CSV_CONTENT = `property_id,address_state,property_type,appraised_value,loan_amount,fico
PROP-0001,TX,multi_family,789683,623203.73,734
PROP-0002,AZ,single_family,793038,558930.55,706
PROP-0003,CA,condo,542351,345756.51,741
PROP-0004,CA,condo,697321,385116.45,628
PROP-0005,AZ,multi_family,883726,533762.86,611
PROP-0006,NY,multi_family,802734,480185.99,667
PROP-0007,GA,townhome,413801,302564.98,759
PROP-0008,TX,single_family,873847,633474.43,616
PROP-0009,WA,townhome,594656,488231.47,741
PROP-0010,FL,multi_family,705231,647997.80,779
PROP-0011,CA,single_family,515627,294780.06,755
PROP-0012,GA,multi_family,469012,421414.84,596
`;

export function buildDefaultSampleCsvFile() {
  return new File([DEFAULT_SAMPLE_CSV_CONTENT], DEFAULT_SAMPLE_CSV_FILE_NAME, {
    type: "text/csv",
  });
}
